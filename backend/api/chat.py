"""Chat endpoints: status, threads, and asking Claude (contract: docs/api.md, "Chat")."""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import AsyncGenerator, Iterator
from typing import TYPE_CHECKING, Any

import anyio
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlmodel import Session
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from backend.ai import chat, store
from backend.ai.key import make_client
from backend.core.models import ChatThread

if TYPE_CHECKING:
    from backend.api.app import Runtime

SETUP = (
    "Run jku-hub set-anthropic-key on the machine (or in the server's terminal) to turn on the "
    "assistant."
)
NO_KEY = "No Anthropic API key is stored. Run jku-hub set-anthropic-key."
BUSY = "Another question is still being answered."
# one answer at a time, process-wide; released when the answer ends or is stopped
ASK_LOCK = threading.Lock()
_END = object()

log = logging.getLogger("jkuhub.chat")


class Ask(BaseModel):
    thread_id: int | None = None
    question: str

    @field_validator("question")
    @classmethod
    def _length(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= 4000:
            raise ValueError("the question must be 1 to 4000 characters")
        return value


class Lease:
    """The right to answer (ASK_LOCK, taken by the caller). ``release`` is safe to call twice."""

    def __init__(self) -> None:
        self._mutex = threading.Lock()
        self._held = True

    def release(self) -> None:
        with self._mutex:
            held, self._held = self._held, False
        if held:
            ASK_LOCK.release()


def _line(event: dict[str, Any]) -> bytes:
    return (json.dumps(event, ensure_ascii=False) + "\n").encode()


async def ndjson(
    first: dict[str, Any], events: Iterator[dict[str, Any]], lease: Lease | None = None
) -> AsyncGenerator[bytes, None]:
    """``first``, the events, then ``done``. Holds ASK_LOCK (taken by the caller) until it ends.

    Each step of the sync loop runs in the threadpool. When the client goes away, ``NdjsonResponse``
    closes this generator: the loop is closed too (closing the Anthropic stream, storing nothing
    partial).
    """
    lease = lease or Lease()
    try:
        yield _line(first)
        try:
            while True:
                event = await run_in_threadpool(next, events, _END)
                if event is _END:
                    break
                assert isinstance(event, dict)
                yield _line(event)
        except Exception as exc:
            log.warning("chat answer failed: %s", type(exc).__name__)
            yield _line({"type": "error", "message": "The answer failed with an unexpected error."})
        finally:
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(_close, events)
        yield _line({"type": "done"})
    finally:
        lease.release()


def _close(events: Iterator[dict[str, Any]]) -> None:
    close = getattr(events, "close", None)
    if close is not None:
        close()


class NdjsonResponse(StreamingResponse):
    """Closes its generator when the response ends, also when the client has gone away.

    On a disconnect Starlette only cancels the task iterating the generator. When that happens while
    the generator waits at a ``yield`` (the usual case: the cancel waits for the threadpool step),
    the generator stays suspended until the garbage collector finds it, holding ASK_LOCK and the
    Anthropic stream until then.
    """

    def __init__(self, content: AsyncGenerator[bytes, None], lease: Lease) -> None:
        super().__init__(
            content,
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
        self._content = content
        self._lease = lease

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                try:
                    await self._content.aclose()
                finally:
                    # a generator that never started has no ``finally`` to run
                    self._lease.release()


def register(app: FastAPI, rt: Runtime, auth: list[Any]) -> None:
    @app.get("/api/chat", dependencies=auth)
    def chat_status() -> dict[str, Any]:
        enabled = rt.chat_key() is not None
        with Session(rt.engine) as s:
            usage = store.usage_month(s, rt.now())
        return {
            "enabled": enabled,
            "model": rt.settings.chat_model,
            "setup": None if enabled else SETUP,
            "usage_month": usage,
        }

    @app.post("/api/chat/ask", dependencies=auth)
    def chat_ask(body: Ask) -> StreamingResponse:
        key = rt.chat_key()
        if key is None:
            raise HTTPException(409, NO_KEY)
        if body.thread_id is not None:
            with Session(rt.engine) as s:
                if s.get(ChatThread, body.thread_id) is None:
                    raise HTTPException(404, "no such thread")
        if not ASK_LOCK.acquire(blocking=False):
            raise HTTPException(409, BUSY)
        try:
            now = rt.now()
            with Session(rt.engine) as s:
                if body.thread_id is None:
                    thread = store.create_thread(s, body.question, now=now)
                else:
                    found = s.get(ChatThread, body.thread_id)
                    if found is None:  # deleted meanwhile
                        raise HTTPException(404, "no such thread")
                    thread = found
                # read before add_question commits: the commit expires the thread's attributes
                thread_id = thread.id
                assert thread_id is not None
                first = {"type": "thread", "id": thread_id, "title": thread.title}
                store.add_question(
                    s, thread_id, body.question, chat.question_blocks(body.question, now), now=now
                )
            client = (rt.chat_client or make_client)(key)
            events = chat.answer(
                app,
                client,
                rt.engine,
                thread_id,
                model=rt.settings.chat_model,
                effort=rt.settings.chat_effort,
                now=rt.now,
            )
        except BaseException:
            ASK_LOCK.release()
            raise
        lease = Lease()
        return NdjsonResponse(ndjson(first, events, lease), lease)

    @app.get("/api/chat/threads", dependencies=auth)
    def chat_threads() -> list[dict[str, Any]]:
        with Session(rt.engine) as s:
            return store.list_threads(s)

    @app.get("/api/chat/threads/{thread_id}", dependencies=auth)
    def chat_thread(thread_id: int) -> dict[str, Any]:
        with Session(rt.engine) as s:
            try:
                return store.thread_view(s, thread_id)
            except store.NoSuchThread:
                raise HTTPException(404, "no such thread") from None

    @app.delete("/api/chat/threads/{thread_id}", status_code=204, dependencies=auth)
    def delete_chat_thread(thread_id: int) -> Response:
        with Session(rt.engine) as s:
            if not store.delete_thread(s, thread_id):
                raise HTTPException(404, "no such thread")
        return Response(status_code=204)

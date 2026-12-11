"""POST /api/chat/ask (backend/api/chat.py): checks, NDJSON framing, errors, Stop.

No network: the model loop ``backend.ai.chat.answer`` is replaced by ``Loop``, which yields
scripted events and stores its round at the end, like the real loop does after a response. The
Anthropic client is built on an httpx2.MockTransport that records every request it gets; the one
test with the real loop serves it a scripted stream (tests/core/sse.py).
"""

from __future__ import annotations

import contextlib
import json
import logging
import threading
from collections.abc import AsyncGenerator, Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anthropic
import anyio
import httpx2
import keyring
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session
from starlette.types import Message

from backend.ai import chat as ai_chat
from backend.ai import store
from backend.ai.key import make_async_client
from backend.ai.store import Usage
from backend.api import chat as api_chat
from backend.api import security
from backend.api.app import Runtime, create_app
from backend.api.chat import ASK_LOCK, BUSY, NO_KEY
from backend.connectors.base import SyncResult
from backend.core.config import Settings
from tests.core import sse
from tests.core.sse import Script
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # 10:00 in Vienna
KEY = "sk-ant-api03-PLANTED-ask-key-1a2b3c"
SECRET = "PLANTED-secret-in-the-exception-4d5e6f"
QUESTION = "Wann ist die Prüfung in Analysis?"
FAILED = "The answer failed with an unexpected error."
REAL_ANSWER = ai_chat.answer


class Loop:
    """Stands in for ``backend.ai.chat.answer``: one text event per entry of ``texts``, then the
    round is stored (the real loop stores a round only once its response is complete)."""

    def __init__(self) -> None:
        self.calls: list[int] = []
        self.texts = ["Die Prüfung ", "ist am Montag."]
        self.fail: Exception | None = None  # raised after the texts, before the round is stored
        self.gate: threading.Event | None = None  # the second step waits for it (a slow stream)
        self.hang = False  # the second step waits for Anthropic until it is cancelled
        self.first_view: dict[str, Any] | None = None
        self.closed = False
        self.cancelled = False

    def __call__(
        self,
        app: FastAPI,
        client: anthropic.AsyncAnthropic,
        engine: Engine,
        thread_id: int,
        *,
        model: str,
        effort: str,
        now: Callable[[], datetime],
    ) -> AsyncGenerator[dict[str, Any], None]:
        self.calls.append(thread_id)
        return self._run(engine, thread_id, now)

    async def _run(
        self, engine: Engine, thread_id: int, now: Callable[[], datetime]
    ) -> AsyncGenerator[dict[str, Any], None]:
        try:
            with Session(engine) as s:
                self.first_view = store.thread_view(s, thread_id)
            for n, text in enumerate(self.texts):
                if n and self.gate is not None:
                    assert await anyio.to_thread.run_sync(self.gate.wait, 5)
                if n and self.hang:
                    await anyio.sleep_forever()
                yield {"type": "text", "text": text}
            if self.fail is not None:
                raise self.fail
            answer = "".join(self.texts)
            with Session(engine) as s:
                blocks = [{"type": "text", "text": answer}]
                store.add_round(
                    s,
                    thread_id,
                    blocks,
                    answer,
                    [],
                    None,
                    "fake",
                    Usage(1, 1),
                    None,
                    ends=True,
                    now=now(),
                )
        except anyio.get_cancelled_exc_class():
            self.cancelled = True
            raise
        finally:
            self.closed = True


@dataclass
class Env:
    client: TestClient
    app: FastAPI
    engine: Engine
    key: list[str | None]
    loop: Loop
    requests: list[httpx2.Request] = field(default_factory=list)
    client_keys: list[str] = field(default_factory=list)
    # replies for the real loop; with none, every request gets a 500
    script: Script = field(default_factory=lambda: Script([]))


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    assert not ASK_LOCK.locked()
    yield
    keyring.set_keyring(previous)
    if ASK_LOCK.locked():  # a failed test must not make the following ones busy
        ASK_LOCK.release()


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Env:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult()))
    loop = Loop()
    # backend.api.chat calls it as chat.answer(...), looked up on the module at each ask
    assert api_chat.chat is ai_chat  # type: ignore[attr-defined]
    monkeypatch.setattr(ai_chat, "answer", loop)
    requests: list[httpx2.Request] = []
    client_keys: list[str] = []
    script = Script([])

    def record(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        if script.replies:
            return script(request)
        return httpx2.Response(500, json={"type": "error"})

    def chat_client(key: str) -> anthropic.AsyncAnthropic:
        client_keys.append(key)
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(record))
        return make_async_client(key, http).with_options(max_retries=0)

    key: list[str | None] = [KEY]
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    runtime = Runtime(
        r.engine, r, settings, now=lambda: NOW, chat_key=lambda: key[0], chat_client=chat_client
    )
    app = create_app(runtime)
    client = TestClient(app)
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return Env(client, app, r.engine, key, loop, requests, client_keys, script)


def lines(response: Any) -> list[dict[str, Any]]:
    body = response.content.decode()
    assert body.endswith("\n")
    return [json.loads(line) for line in body.split("\n")[:-1]]


def turns(engine: Engine, thread_id: int) -> list[dict[str, Any]]:
    with Session(engine) as s:
        result: list[dict[str, Any]] = store.thread_view(s, thread_id)["turns"]
        return result


def thread_count(engine: Engine) -> int:
    with Session(engine) as s:
        return len(store.list_threads(s))


def seed_thread(engine: Engine) -> int:
    with Session(engine) as s:
        thread = store.create_thread(s, "Was steht an?", now=NOW)
        assert thread.id is not None
        return thread.id


def test_ask_needs_a_login(env: Env) -> None:
    env.client.cookies.clear()
    assert env.client.post("/api/chat/ask", json={"question": QUESTION}).status_code == 401
    assert env.loop.calls == [] and thread_count(env.engine) == 0


def test_without_a_key_nothing_is_asked(env: Env) -> None:
    env.key[0] = None
    response = env.client.post("/api/chat/ask", json={"question": QUESTION})
    assert response.status_code == 409
    assert response.json()["detail"] == NO_KEY
    assert env.requests == [] and env.client_keys == [] and env.loop.calls == []
    assert thread_count(env.engine) == 0
    assert not ASK_LOCK.locked()


def test_unknown_thread(env: Env) -> None:
    response = env.client.post("/api/chat/ask", json={"thread_id": 999, "question": QUESTION})
    assert response.status_code == 404
    assert env.loop.calls == [] and thread_count(env.engine) == 0
    assert not ASK_LOCK.locked()


@pytest.mark.parametrize("question", ["", "   \n\t ", "x" * 4001, " " + "x" * 4001 + " "])
def test_question_length_is_checked(env: Env, question: str) -> None:
    response = env.client.post("/api/chat/ask", json={"question": question})
    assert response.status_code == 422
    assert env.loop.calls == [] and thread_count(env.engine) == 0
    assert not ASK_LOCK.locked()


def test_4000_characters_are_accepted_after_stripping(env: Env) -> None:
    question = "x" * 4000
    response = env.client.post("/api/chat/ask", json={"question": f"  {question}\n"})
    assert response.status_code == 200
    first = lines(response)[0]
    assert turns(env.engine, first["id"])[0]["text"] == question


def test_busy_while_another_answer_runs(env: Env) -> None:
    assert ASK_LOCK.acquire(blocking=False)
    try:
        response = env.client.post("/api/chat/ask", json={"question": QUESTION})
    finally:
        ASK_LOCK.release()
    assert response.status_code == 409
    assert response.json()["detail"] == BUSY == "Another question is still being answered."
    assert env.loop.calls == [] and thread_count(env.engine) == 0
    assert env.client.post("/api/chat/ask", json={"question": QUESTION}).status_code == 200


def test_busy_while_a_first_answer_streams(env: Env) -> None:
    env.loop.gate = threading.Event()
    first: dict[str, Any] = {}

    def ask() -> None:
        first["response"] = env.client.post("/api/chat/ask", json={"question": QUESTION})

    worker = threading.Thread(target=ask)
    worker.start()
    try:
        for _ in range(500):  # the first ask holds the lock once its loop has started
            if env.loop.first_view is not None:
                break
            threading.Event().wait(0.01)
        assert ASK_LOCK.locked()
        second = env.client.post("/api/chat/ask", json={"question": "Und Algebra?"})
        assert second.status_code == 409 and second.json()["detail"] == BUSY
    finally:
        env.loop.gate.set()
        worker.join(10)
    assert [e["type"] for e in lines(first["response"])] == ["thread", "text", "text", "done"]
    assert thread_count(env.engine) == 1 and not ASK_LOCK.locked()


def test_new_thread_ndjson_framing(env: Env) -> None:
    response = env.client.post("/api/chat/ask", json={"question": f"  {QUESTION}  "})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/x-ndjson"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-accel-buffering"] == "no"
    assert "Prüfung".encode() in response.content and b"\\u00fc" not in response.content
    events = lines(response)
    tid = events[0]["id"]
    assert events == [
        {"type": "thread", "id": tid, "title": QUESTION},
        {"type": "text", "text": "Die Prüfung "},
        {"type": "text", "text": "ist am Montag."},
        {"type": "done"},
    ]
    assert env.loop.calls == [tid] and env.client_keys == [KEY] and env.requests == []
    assert [t["role"] for t in turns(env.engine, tid)] == ["user", "assistant"]
    assert not ASK_LOCK.locked()


def test_existing_thread_keeps_its_id_and_title(env: Env) -> None:
    tid = seed_thread(env.engine)
    response = env.client.post("/api/chat/ask", json={"thread_id": tid, "question": QUESTION})
    events = lines(response)
    assert events[0] == {"type": "thread", "id": tid, "title": "Was steht an?"}
    assert events[-1] == {"type": "done"}
    assert env.loop.calls == [tid] and thread_count(env.engine) == 1


def test_question_is_saved_before_the_loop_starts(env: Env) -> None:
    response = env.client.post("/api/chat/ask", json={"question": QUESTION})
    assert lines(response)[-1] == {"type": "done"}
    assert env.loop.first_view is not None
    assert env.loop.first_view["turns"] == [
        {"role": "user", "text": QUESTION, "at": "2030-10-07T10:00:00+02:00"}
    ]


def test_loop_failure_ends_with_error_then_done(env: Env, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    env.loop.fail = RuntimeError(f"{SECRET} {KEY} {QUESTION}")
    response = env.client.post("/api/chat/ask", json={"question": QUESTION})
    events = lines(response)
    assert [e["type"] for e in events] == ["thread", "text", "text", "error", "done"]
    assert events[3] == {"type": "error", "message": FAILED}
    assert SECRET not in response.text and KEY not in response.text
    assert "RuntimeError" in caplog.text
    for secret in (SECRET, KEY, QUESTION, "Prüfung"):
        assert secret not in caplog.text
    assert env.loop.closed and not ASK_LOCK.locked()
    assert [t["role"] for t in turns(env.engine, events[0]["id"])] == ["user"]
    env.loop.fail = None
    again = env.client.post("/api/chat/ask", json={"question": QUESTION})
    assert again.status_code == 200 and lines(again)[-1] == {"type": "done"}


def test_stop_closes_the_loop_and_releases_the_lock(env: Env) -> None:
    """Stop, as the wrapper sees it: the response generator is closed after the first text."""
    with Session(env.engine) as s:
        thread = store.create_thread(s, QUESTION, now=NOW)
        assert thread.id is not None
        tid = thread.id
        store.add_question(s, tid, QUESTION, ai_chat.question_blocks(QUESTION, NOW), now=NOW)
    assert ASK_LOCK.acquire(blocking=False)  # taken by chat_ask before it returns the response
    client = make_async_client(KEY)  # never used by the loop
    events = env.loop(env.app, client, env.engine, tid, model="m", effort="e", now=lambda: NOW)
    first = {"type": "thread", "id": tid, "title": QUESTION}

    async def read_then_stop() -> list[dict[str, Any]]:
        stream = api_chat.ndjson(first, events)
        seen: list[dict[str, Any]] = []
        async for chunk in stream:
            seen.append(json.loads(chunk))
            if seen[-1]["type"] == "text":
                break
        await stream.aclose()
        return seen

    seen = anyio.run(read_then_stop)
    assert seen == [first, {"type": "text", "text": "Die Prüfung "}]
    assert env.loop.closed
    assert not ASK_LOCK.locked()
    assert turns(env.engine, tid) == [
        {"role": "user", "text": QUESTION, "at": "2030-10-07T10:00:00+02:00"}
    ]
    again = env.client.post("/api/chat/ask", json={"thread_id": tid, "question": QUESTION})
    assert again.status_code == 200 and lines(again)[-1] == {"type": "done"}


def ask_then_leave(
    env: Env, observe: Callable[[], dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """POST /api/chat/ask as uvicorn runs it; the client goes away after the first text line.

    ``observe`` runs right after the app returns, before the event loop runs anything else.
    """
    cookie = env.client.cookies.get(security.COOKIE)
    assert cookie
    body = json.dumps({"question": QUESTION}).encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},  # what uvicorn reports
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/chat/ask",
        "raw_path": b"/api/chat/ask",
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"testserver"),
            (b"content-type", b"application/json"),
            (b"cookie", f"{security.COOKIE}={cookie}".encode()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    state: dict[str, Any] = {}

    async def call() -> list[Message]:
        sent: list[Message] = []
        text_seen = anyio.Event()
        asked = False

        async def receive() -> dict[str, Any]:
            nonlocal asked
            if not asked:
                asked = True
                return {"type": "http.request", "body": body, "more_body": False}
            await text_seen.wait()
            return {"type": "http.disconnect"}

        async def send(message: Message) -> None:
            sent.append(message)
            if b'"type": "text"' in message.get("body", b""):
                text_seen.set()

        await env.app(scope, receive, send)
        state.update(observe())
        return sent

    sent = anyio.run(call)
    chunks = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return [json.loads(line) for line in chunks.decode().splitlines()], state


def test_client_disconnect_closes_the_loop_and_releases_the_lock(env: Env) -> None:
    """Stop over HTTP: the client goes away while the loop waits for the next event."""
    env.loop.hang = True
    events, state = ask_then_leave(
        env,
        lambda: {
            "cancelled": env.loop.cancelled,
            "closed": env.loop.closed,
            "locked": ASK_LOCK.locked(),
        },
    )
    assert events[0]["type"] == "thread"
    assert events[1:] == [{"type": "text", "text": "Die Prüfung "}]  # the client has gone
    assert state == {"cancelled": True, "closed": True, "locked": False}
    tid = events[0]["id"]
    assert [t["role"] for t in turns(env.engine, tid)] == ["user"]
    env.loop.hang = False
    again = env.client.post("/api/chat/ask", json={"thread_id": tid, "question": QUESTION})
    assert again.status_code == 200 and lines(again)[-1] == {"type": "done"}


def test_stop_while_claude_thinks_closes_the_anthropic_stream(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real loop: the client goes away while Anthropic sends nothing (Claude thinks). The read
    is cancelled and the Anthropic response closed before the app returns; on a server that closes
    the connection, so Anthropic stops generating and billing."""
    monkeypatch.setattr(ai_chat, "answer", REAL_ANSWER)
    hang = sse.hang("Die Prüfung ")
    env.script.replies.append(hang)
    events, state = ask_then_leave(
        env, lambda: {"closed": hang.closed, "locked": ASK_LOCK.locked()}
    )
    assert events[1:] == [{"type": "text", "text": "Die Prüfung "}]
    assert state == {"closed": True, "locked": False}
    assert len(env.requests) == 1
    tid = events[0]["id"]
    assert [t["role"] for t in turns(env.engine, tid)] == ["user"]
    with Session(env.engine) as s:
        assert store.usage_month(s, NOW)["answers"] == 0


async def no_events() -> AsyncGenerator[dict[str, Any], None]:
    events: list[dict[str, Any]] = []
    for event in events:
        yield event


async def _call_response(send_fails_on: str | None, disconnect_first: bool = False) -> None:
    """Runs the ask response as the server would, holding ASK_LOCK like ``chat_ask`` does."""
    assert ASK_LOCK.acquire(blocking=False)
    lease = api_chat.Lease()
    response = api_chat.NdjsonResponse(
        api_chat.ndjson({"type": "thread", "id": 1, "title": "t"}, no_events(), lease), lease
    )

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == send_fails_on:
            raise OSError("client gone")

    scope = {"type": "http", "method": "POST", "path": "/", "headers": []}
    with contextlib.suppress(OSError):
        await response(scope, receive, send)


@pytest.mark.parametrize("fails_on", ["http.response.start", "http.response.body"])
def test_the_lock_is_released_when_the_response_never_gets_going(fails_on: str) -> None:
    anyio.run(_call_response, fails_on)
    assert ASK_LOCK.acquire(blocking=False)
    ASK_LOCK.release()


def test_the_lock_is_released_once_when_the_generator_never_started() -> None:
    async def run() -> None:
        assert ASK_LOCK.acquire(blocking=False)
        lease = api_chat.Lease()
        response = api_chat.NdjsonResponse(
            api_chat.ndjson({"type": "thread"}, no_events(), lease), lease
        )
        await response._content.aclose()  # unstarted: no ``finally`` runs
        assert ASK_LOCK.locked()
        lease.release()
        lease.release()  # a second release must not free someone else's lock
        assert ASK_LOCK.acquire(blocking=False)  # taken by the next answer
        lease.release()
        assert ASK_LOCK.locked()
        ASK_LOCK.release()

    anyio.run(run)

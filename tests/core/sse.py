"""Scripted Anthropic Messages API streaming responses, served by an httpx2 mock transport.

``stream(...)`` builds one streamed response as the SSE bytes the SDK parses (``event:`` and
``data:`` lines, a blank line after each event): ``message_start``, then per content block
``content_block_start`` / ``content_block_delta`` (``text_delta``, ``input_json_delta``) /
``content_block_stop``, then ``message_delta`` (stop reason, usage) and ``message_stop``.

``Script`` is the transport handler: it serves its replies in order (a stream, an error status
with a JSON error body, an exception to raise, or a ``Hang``) and records every request. No
network.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import anthropic
import anyio
import httpx2

from backend.ai.key import make_async_client

KEY = "sk-test"
MODEL = "claude-opus-5-5"


def text(*chunks: str) -> dict[str, Any]:
    """A text block, streamed as one ``text_delta`` per chunk."""
    return {
        "start": {"type": "text", "text": ""},
        "deltas": [{"type": "text_delta", "text": c} for c in chunks],
    }


def tool_use(id: str, name: str, *json_chunks: str) -> dict[str, Any]:
    """A tool_use block whose input arrives as ``input_json_delta`` chunks (raw JSON text)."""
    return {
        "start": {"type": "tool_use", "id": id, "name": name, "input": {}},
        "deltas": [{"type": "input_json_delta", "partial_json": c} for c in json_chunks],
    }


def fallback(from_model: str, to_model: str) -> dict[str, Any]:
    """A ``fallback`` boundary: a start/stop pair without deltas."""
    return {
        "start": {
            "type": "fallback",
            "from": {"model": from_model},
            "to": {"model": to_model},
            "trigger": {"type": "refusal", "category": None},
        },
        "deltas": [],
    }


def stream(
    *blocks: dict[str, Any],
    stop_reason: str = "end_turn",
    model: str = MODEL,
    usage: tuple[int, int, int, int] = (100, 20, 50, 5),
    error: dict[str, Any] | None = None,
) -> bytes:
    """One streamed response. ``usage``: input, output, cache read, cache write tokens.

    ``error`` (an API error object) ends the stream with an ``error`` event after the blocks.
    """
    input_tokens, output_tokens, cache_read, cache_write = usage
    events: list[tuple[str, dict[str, Any]]] = [
        (
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": "msg_test",
                    "type": "message",
                    "role": "assistant",
                    "model": model,
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": {
                        "input_tokens": input_tokens,
                        "output_tokens": 1,
                        "cache_read_input_tokens": cache_read,
                        "cache_creation_input_tokens": cache_write,
                    },
                },
            },
        ),
        ("ping", {"type": "ping"}),
    ]
    for index, block in enumerate(blocks):
        events.append(
            (
                "content_block_start",
                {"type": "content_block_start", "index": index, "content_block": block["start"]},
            )
        )
        events += [
            ("content_block_delta", {"type": "content_block_delta", "index": index, "delta": d})
            for d in block["deltas"]
        ]
        events.append(("content_block_stop", {"type": "content_block_stop", "index": index}))
    if error is not None:
        events.append(("error", {"type": "error", "error": error}))
    else:
        events += [
            (
                "message_delta",
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                    "usage": {"output_tokens": output_tokens},
                },
            ),
            ("message_stop", {"type": "message_stop"}),
        ]
    return "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events).encode()


def answer(*chunks: str, **kwargs: Any) -> bytes:
    """A plain answer: one text block."""
    return stream(text(*chunks), **kwargs)


@dataclass(frozen=True)
class Status:
    """An error response: HTTP status with the API's JSON error body."""

    code: int
    type: str
    message: str = "error"


ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    403: "permission_error",
    404: "not_found_error",
    429: "rate_limit_error",
    500: "api_error",
    529: "overloaded_error",
}


def status(code: int) -> Status:
    return Status(code, ERROR_TYPES[code])


class Hang(httpx2.AsyncByteStream):
    """A response body that sends ``head`` and then waits for ever, as while Claude thinks or
    writes a long tool input. ``closed``: the app closed the response, which on a real connection
    closes the socket, so Anthropic stops generating."""

    def __init__(self, head: bytes) -> None:
        self.head = head
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield self.head
        await anyio.sleep_forever()

    async def aclose(self) -> None:
        self.closed = True


def hang(*chunks: str) -> Hang:
    """A response that streams a text block's ``chunks`` and then waits."""
    full = stream(text(*chunks)).decode()
    return Hang(full[: full.index("event: content_block_stop")].encode())


Reply = bytes | Status | Exception | Hang


@dataclass
class Script:
    """The mock transport's handler: one scripted reply per request, in order."""

    replies: list[Reply]
    requests: list[httpx2.Request] = field(default_factory=list)

    @property
    def bodies(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests]

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if len(self.requests) > len(self.replies):
            raise AssertionError(f"unexpected request {len(self.requests)}")
        reply = self.replies[len(self.requests) - 1]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, Hang):
            headers = {"content-type": "text/event-stream"}
            return httpx2.Response(200, stream=reply, headers=headers, request=request)
        if isinstance(reply, Status):
            body = {"type": "error", "error": {"type": reply.type, "message": reply.message}}
            return httpx2.Response(reply.code, json=body, request=request)
        return httpx2.Response(
            200, content=reply, headers={"content-type": "text/event-stream"}, request=request
        )

    def client(self) -> anthropic.AsyncAnthropic:
        """The chat's client (``make_async_client``) on this transport, without retries."""
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self))
        return make_async_client(KEY, http_client=http).with_options(max_retries=0)

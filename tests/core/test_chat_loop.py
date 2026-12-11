"""The chat loop (backend/ai/chat.py) against scripted Messages API streams (tests/core/sse.py)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import anyio
import httpx2
import keyring
import pytest
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from backend.ai import chat, store
from backend.ai.tools import TOOLS
from backend.api.app import Runtime, create_app
from backend.connectors.base import Health
from backend.core.config import Settings
from backend.core.models import ChatMessage
from tests.core import sse
from tests.core.sse import KEY, MODEL, Script, fallback, status, stream, text, tool_use
from tests.core.test_auth import MemoryKeyring
from tests.core.test_m2_api import first
from tests.core.test_runner_api import FakeConnector, runner

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # Monday, 10:00 in Vienna
SONNET = "claude-sonnet-5-5"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


@dataclass
class Env:
    app: FastAPI
    engine: Engine


@pytest.fixture
def env(tmp_path: Path) -> Env:
    """An app with the milestone 2 data (deadline "Abgabe A") for the tools to read."""
    r = runner(tmp_path, FakeConnector(first()))
    assert r.run("fake") is Health.OK
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    runtime = Runtime(r.engine, r, settings, now=lambda: NOW, chat_key=lambda: None)
    return Env(create_app(runtime), r.engine)


@dataclass
class Run:
    events: list[dict[str, Any]]
    script: Script
    thread_id: int

    @property
    def bodies(self) -> list[dict[str, Any]]:
        return self.script.bodies


def ask(
    env: Env,
    question: str,
    *replies: sse.Reply,
    model: str = MODEL,
    thread_id: int | None = None,
) -> Run:
    """Stores the question as the endpoint does, then drains ``answer``."""
    with Session(env.engine) as s:
        if thread_id is None:
            thread = store.create_thread(s, question, now=NOW)
            assert thread.id is not None
            thread_id = thread.id
        store.add_question(s, thread_id, question, chat.question_blocks(question, NOW), now=NOW)
    script = Script(list(replies))
    client = script.client()

    async def drain() -> list[dict[str, Any]]:
        events = chat.answer(
            env.app, client, env.engine, thread_id, model=model, effort="high", now=lambda: NOW
        )
        return [event async for event in events]

    events = anyio.run(drain)
    assert client.is_closed()
    return Run(events, script, thread_id)


def texts(events: list[dict[str, Any]]) -> str:
    return "".join(e["text"] for e in events if e["type"] == "text")


def view(env: Env, thread_id: int) -> list[dict[str, Any]]:
    with Session(env.engine) as s:
        turns: list[dict[str, Any]] = store.thread_view(s, thread_id)["turns"]
        return turns


def stored(env: Env, thread_id: int) -> list[tuple[str, list[dict[str, Any]]]]:
    with Session(env.engine) as s:
        rows = s.exec(
            select(ChatMessage)
            .where(ChatMessage.thread_id == thread_id)
            .order_by(col(ChatMessage.id))
        ).all()
        return [(m.kind, json.loads(m.content)) for m in rows]


def usage(env: Env) -> dict[str, int]:
    with Session(env.engine) as s:
        return store.usage_month(s, NOW)


def results_of(message: dict[str, Any]) -> dict[str, dict[str, Any]]:
    assert message["role"] == "user"
    return {b["tool_use_id"]: b for b in message["content"] if b["type"] == "tool_result"}


def assert_valid(messages: list[dict[str, Any]]) -> None:
    """Roles alternate from a user message; every tool_use is answered in the next message."""
    assert messages[0]["role"] == "user"
    assert all(a["role"] != b["role"] for a, b in pairwise(messages))
    for n, m in enumerate(messages):
        ids = {b["id"] for b in m["content"] if b["type"] == "tool_use"}
        if ids:
            assert set(results_of(messages[n + 1])) == ids


def tool_round(*uses: tuple[str, str, str], before: str | None = None) -> bytes:
    blocks = ([text(before)] if before else []) + [tool_use(*u) for u in uses]
    return stream(*blocks, stop_reason="tool_use")


# --- answers and storage ------------------------------------------------------------------


def test_a_plain_answer_is_streamed_stored_and_counted(env: Env) -> None:
    run = ask(env, "Was steht an?", sse.answer("Heute ", "nichts."))
    assert run.events == [{"type": "text", "text": "Heute "}, {"type": "text", "text": "nichts."}]
    assert view(env, run.thread_id)[1] == {
        "role": "assistant",
        "text": "Heute nichts.",
        "tools": [],
        "notice": None,
        "at": "2030-10-07T10:00:00+02:00",
    }
    kinds = [k for k, _ in stored(env, run.thread_id)]
    assert kinds == ["question", "answer"]
    assert usage(env) == {
        "answers": 1,
        "input_tokens": 100,
        "output_tokens": 20,
        "cache_read_tokens": 50,
        "cache_write_tokens": 5,
    }


def test_two_text_blocks_are_joined_by_a_blank_line(env: Env) -> None:
    run = ask(env, "Was steht an?", stream(text("Erstens."), text("Zwei", "tens.")))
    assert run.events == [
        {"type": "text", "text": "Erstens."},
        {"type": "text", "text": "\n\n"},
        {"type": "text", "text": "Zwei"},
        {"type": "text", "text": "tens."},
    ]
    assert view(env, run.thread_id)[1]["text"] == "Erstens.\n\nZweitens." == texts(run.events)


def test_a_tool_round_then_an_answer(env: Env) -> None:
    run = ask(
        env,
        "Was ist fällig?",
        tool_round(("tu_1", "deadlines", "{}"), before="Ich schaue nach."),
        sse.answer("Abgabe A ist fällig."),
    )
    assert run.events == [
        {"type": "text", "text": "Ich schaue nach."},
        {"type": "tool", "label": "Deadlines"},
        {"type": "text", "text": "\n\n"},
        {"type": "text", "text": "Abgabe A ist fällig."},
    ]
    first_body, second_body = run.bodies
    assert len(first_body["messages"]) == 1
    question, assistant, results = second_body["messages"]
    assert question == first_body["messages"][0]
    assert assistant["role"] == "assistant"
    assert [b["type"] for b in assistant["content"]] == ["text", "tool_use"]
    used = assistant["content"][1]
    assert (used["id"], used["name"], used["input"]) == ("tu_1", "deadlines", {})
    result = results_of(results)["tu_1"]
    assert "is_error" not in result and "Abgabe A" in result["content"]
    kinds = stored(env, run.thread_id)
    assert [k for k, _ in kinds] == ["question", "answer", "tool_results", "answer"]
    assert kinds[2][1] == results["content"]
    turn = view(env, run.thread_id)[1]
    assert turn["text"] == "Ich schaue nach.\n\nAbgabe A ist fällig." == texts(run.events)
    assert turn["tools"] == ["Deadlines"]
    assert usage(env)["answers"] == 1 and usage(env)["input_tokens"] == 200


def test_a_tool_event_fires_once_per_label(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        tool_round(("tu_1", "deadlines", "{}"), ("tu_2", "deadlines", '{"include_done": true}')),
        tool_round(("tu_3", "exams", "{}"), ("tu_4", "deadlines", "{}")),
        sse.answer("Alles klar."),
    )
    assert [e for e in run.events if e["type"] == "tool"] == [
        {"type": "tool", "label": "Deadlines"},
        {"type": "tool", "label": "Exams"},
    ]
    assert set(results_of(run.bodies[2]["messages"][-1])) == {"tu_3", "tu_4"}
    assert view(env, run.thread_id)[1]["tools"] == ["Deadlines", "Exams"]


def test_tool_errors_go_back_as_error_results(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        tool_round(("tu_1", "delete_everything", "{}"), ("tu_2", "deadlines", '{"bogus": 1}')),
        sse.answer("Das ging nicht."),
    )
    results = results_of(run.bodies[1]["messages"][-1])
    assert results["tu_1"]["is_error"] is True
    assert results["tu_1"]["content"].startswith("Unknown tool 'delete_everything'")
    assert results["tu_2"]["is_error"] is True
    assert results["tu_2"]["content"].startswith("Invalid input for deadlines")
    # an unknown tool has no label to show
    assert [e for e in run.events if e["type"] == "tool"] == [
        {"type": "tool", "label": "Deadlines"}
    ]


# --- stop reasons -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stop_reason", "notice"), [("refusal", chat.DECLINED), ("max_tokens", chat.CUT_OFF)]
)
def test_refusal_and_cut_off_end_with_a_notice(env: Env, stop_reason: str, notice: str) -> None:
    run = ask(env, "Was steht an?", sse.answer("Die Antwort", stop_reason=stop_reason))
    assert run.events == [
        {"type": "text", "text": "Die Antwort"},
        {"type": "notice", "text": notice},
    ]
    turn = view(env, run.thread_id)[1]
    assert turn["text"] == "Die Antwort" and turn["notice"] == notice
    assert usage(env)["answers"] == 1
    kind = "refused" if stop_reason == "refusal" else "answer"
    assert [k for k, _ in stored(env, run.thread_id)] == ["question", kind]


@pytest.mark.parametrize(
    ("stop_reason", "notice"), [("refusal", chat.DECLINED), ("max_tokens", chat.CUT_OFF)]
)
def test_a_dangling_tool_use_is_answered_with_an_error_result(
    env: Env, stop_reason: str, notice: str
) -> None:
    run = ask(
        env,
        "Was steht an?",
        stream(text("Ich schaue"), tool_use("tu_1", "deadlines"), stop_reason=stop_reason),
    )
    # no tool event: the tool never runs
    assert run.events == [
        {"type": "text", "text": "Ich schaue"},
        {"type": "notice", "text": notice},
    ]
    assert len(run.bodies) == 1
    not_run = {"type": "tool_result", "tool_use_id": "tu_1", "content": chat.NOT_RUN}
    assert stored(env, run.thread_id)[-1] == ("not_run", [{**not_run, "is_error": True}])
    assert view(env, run.thread_id)[1]["tools"] == []
    assert usage(env)["answers"] == 1  # it ended the answer
    nxt = ask(env, "Und morgen?", sse.answer("Nichts."), thread_id=run.thread_id)
    assert nxt.events == [{"type": "text", "text": "Nichts."}]
    messages = nxt.bodies[0]["messages"]
    assert_valid(messages)
    assert messages[-1]["content"][-1] == {"type": "text", "text": "Und morgen?"}
    if stop_reason == "refusal":  # a declined answer is never sent again
        assert [m["role"] for m in messages] == ["user"]
    else:  # a cut-off one stays as context, its tool call answered with an error
        assert [m["role"] for m in messages] == ["user", "assistant", "user"]
        assert messages[1]["content"][0] == {"type": "text", "text": "Ich schaue"}
        assert set(results_of(messages[2])) == {"tu_1"}
    assert usage(env)["answers"] == 2


# --- fallback -----------------------------------------------------------------------------


def test_before_a_fallback_only_text_and_fallback_blocks_are_kept(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        stream(
            text("Teil A."),
            tool_use("tu_x", "deadlines", "{}"),
            fallback(MODEL, SONNET),
            text("Teil B."),
        ),
    )
    assert texts(run.events) == "Teil A.\n\nTeil B."
    # the call dropped at the fallback boundary never runs, so it gets no tool event or chip
    assert not [e for e in run.events if e["type"] == "tool"]
    assert view(env, run.thread_id)[1]["tools"] == []
    kind, blocks = stored(env, run.thread_id)[-1]
    assert kind == "answer"
    assert [b["type"] for b in blocks] == ["text", "fallback", "text"]
    assert blocks[1]["from"] == {"model": MODEL} and blocks[1]["to"] == {"model": SONNET}
    assert view(env, run.thread_id)[1]["text"] == "Teil A.\n\nTeil B."
    with Session(env.engine) as s:
        answers = s.exec(select(ChatMessage).where(ChatMessage.kind == "answer")).all()
        assert [m.model for m in answers] == [SONNET]  # the model that served the answer


def test_a_tool_use_after_a_fallback_is_run_and_echoed(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        stream(
            text("Teil A."),
            fallback(MODEL, SONNET),
            tool_use("tu_1", "deadlines", "{}"),
            stop_reason="tool_use",
        ),
        sse.answer("Abgabe A."),
    )
    assistant, results = run.bodies[1]["messages"][1:]
    assert [b["type"] for b in assistant["content"]] == ["text", "fallback", "tool_use"]
    assert assistant["content"][1]["trigger"] == {"type": "refusal", "category": None}
    assert set(results_of(results)) == {"tu_1"}
    assert_valid(run.bodies[1]["messages"])


# --- bad tool JSON ------------------------------------------------------------------------

BAD_JSON = '{"include_done": nope}'


def test_bad_tool_json_is_retried(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        tool_round(("tu_1", "deadlines", BAD_JSON)),
        sse.answer("Fertig."),
    )
    # the unreadable call never runs, so it gets no tool event
    assert run.events == [{"type": "text", "text": "Fertig."}]
    assert run.bodies[0] == run.bodies[1]  # the same round asked again
    assert [k for k, _ in stored(env, run.thread_id)] == ["question", "answer"]


def test_bad_tool_json_gives_up_after_two_retries(env: Env) -> None:
    bad = tool_round(("tu_1", "deadlines", BAD_JSON))
    run = ask(env, "Was steht an?", bad, bad, bad)
    assert len(run.bodies) == 1 + chat.JSON_RETRIES
    assert run.events[-1] == {"type": "error", "message": chat.UNREADABLE}
    assert chat.UNREADABLE == "Claude sent tool input that could not be read. Try asking again."
    assert [k for k, _ in stored(env, run.thread_id)] == ["question"]
    assert usage(env)["answers"] == 0


def test_bad_tool_json_after_streamed_text_is_not_retried(env: Env) -> None:
    """A retry would show the text a second time, so the answer fails instead."""
    run = ask(env, "Was steht an?", tool_round(("tu_1", "deadlines", BAD_JSON), before="Moment."))
    assert len(run.bodies) == 1
    assert run.events == [
        {"type": "text", "text": "Moment."},
        {"type": "error", "message": chat.UNREADABLE},
    ]
    assert [k for k, _ in stored(env, run.thread_id)] == ["question"]


def test_bad_tool_json_after_text_of_an_earlier_round_is_retried(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        tool_round(("tu_1", "deadlines", "{}"), before="Moment."),
        tool_round(("tu_2", "exams", BAD_JSON)),
        sse.answer("Fertig."),
    )
    assert len(run.bodies) == 3
    assert texts(run.events) == "Moment.\n\nFertig."


# --- API errors ---------------------------------------------------------------------------

UNAVAILABLE = (
    f"The model {MODEL} is not available for this API key. Set JKU_HUB_CHAT_MODEL to a model "
    "the key can use."
)
FAILING = "Anthropic is overloaded or failing right now. Try again shortly."


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (
            status(401),
            "Anthropic refused the API key. Run jku-hub set-anthropic-key with a valid key.",
        ),
        (status(403), UNAVAILABLE),
        (status(404), UNAVAILABLE),
        (status(429), "Anthropic is rate limiting this API key. Try again in a minute."),
        (status(500), FAILING),
        (status(529), FAILING),
        (
            sse.stream(text("Halb"), error={"type": "overloaded_error", "message": "Overloaded"}),
            FAILING,
        ),
        (
            httpx2.ConnectError("connection refused"),
            "Cannot reach Anthropic. Check the internet connection.",
        ),
        (httpx2.ReadTimeout("timed out"), "Cannot reach Anthropic. Check the internet connection."),
    ],
    ids=["401", "403", "404", "429", "500", "529", "mid-stream", "connect", "timeout"],
)
def test_api_errors_are_explained(env: Env, reply: sse.Reply, message: str) -> None:
    run = ask(env, "Was steht an?", reply)
    assert run.events[-1] == {"type": "error", "message": message}
    assert KEY not in json.dumps(run.events)
    assert [k for k, _ in stored(env, run.thread_id)] == ["question"]
    assert usage(env)["answers"] == 0


def test_a_bad_request_quotes_the_api_message(env: Env) -> None:
    run = ask(env, "Was steht an?", sse.Status(400, "invalid_request_error", "messages: bad"))
    (event,) = run.events
    assert event["type"] == "error"
    assert event["message"].startswith("Anthropic rejected the request: ")
    assert "messages: bad" in event["message"] and KEY not in event["message"]


def test_a_failed_round_is_not_stored_but_earlier_rounds_are(env: Env) -> None:
    run = ask(
        env,
        "Was steht an?",
        tool_round(("tu_1", "deadlines", "{}")),
        stream(text("Halb"), error={"type": "api_error", "message": "Internal error"}),
    )
    assert run.events[-2:] == [
        {"type": "text", "text": "Halb"},
        {"type": "error", "message": FAILING},
    ]
    assert [k for k, _ in stored(env, run.thread_id)] == ["question", "answer", "tool_results"]


# --- the request --------------------------------------------------------------------------


def test_the_last_request_must_answer(env: Env) -> None:
    rounds = [tool_round((f"tu_{n}", "deadlines", "{}")) for n in range(chat.MAX_REQUESTS - 1)]
    run = ask(env, "Was steht an?", *rounds, sse.answer("Genug gelesen."))
    assert len(run.bodies) == chat.MAX_REQUESTS == 8
    assert all("tool_choice" not in b for b in run.bodies[:-1])
    assert run.bodies[-1]["tool_choice"] == {"type": "none"}
    assert run.events[-1] == {"type": "text", "text": "Genug gelesen."}
    assert usage(env)["answers"] == 1


def test_a_tool_use_in_the_last_request_is_not_run(env: Env) -> None:
    rounds = [tool_round((f"tu_{n}", "deadlines", "{}")) for n in range(chat.MAX_REQUESTS)]
    run = ask(env, "Was steht an?", *rounds)  # a ninth request would fail the script
    assert len(run.bodies) == chat.MAX_REQUESTS
    kind, results = stored(env, run.thread_id)[-1]
    assert kind == "not_run" and results[0]["is_error"] is True
    assert usage(env)["answers"] == 1


@pytest.mark.parametrize(
    ("model", "fallbacks"),
    [
        ("claude-opus-5-5", True),
        ("claude-opus-5", True),
        ("claude-sonnet-5-5", True),
        ("claude-fable-1", True),
        ("claude-haiku-4-5", False),
        ("claude-sonnet-4-6", False),
    ],
)
def test_the_request_body(env: Env, model: str, fallbacks: bool) -> None:
    question = "Was steht diese Woche an?"
    run = ask(env, question, sse.answer("Nichts.", model=model), model=model)
    (body,) = run.bodies
    (request,) = run.script.requests
    assert request.url == "https://api.anthropic.com/v1/messages"
    assert body["model"] == model
    assert body["max_tokens"] == 32_000
    assert body["stream"] is True
    assert body["system"] == chat.SYSTEM
    assert body["tools"] == json.loads(json.dumps(TOOLS))
    assert body["output_config"] == {"effort": "high"}
    assert body["cache_control"] == {"type": "ephemeral"}
    assert body["messages"] == [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Asked on Monday, 07 October 2030, 10:00 Europe/Vienna"},
                {"type": "text", "text": question},
            ],
        }
    ]
    for absent in ("thinking", "temperature", "tool_choice"):
        assert absent not in body
    beta = request.headers.get("anthropic-beta", "")
    if fallbacks:
        assert body["fallbacks"] == "default"
        assert beta.split(",") == ["server-side-fallback-2026-07-01"]
    else:
        assert "fallbacks" not in body
        assert "server-side-fallback" not in beta


def test_the_system_prompt_has_no_date() -> None:
    assert not re.search(r"\d", chat.SYSTEM)
    for word in ("Monday", "October", "today is", "Asked on"):
        assert word not in chat.SYSTEM


# --- logging (G7) -------------------------------------------------------------------------


def test_nothing_private_is_logged(env: Env, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    question = "Geheime Frage 4711?"
    reply = "Geheime Antwort 0815."
    run = ask(
        env,
        question,
        tool_round(("tu_1", "deadlines", "{}"), ("tu_2", "nope", "{}")),
        sse.answer(reply),
    )
    assert texts(run.events) == reply
    result = results_of(run.bodies[1]["messages"][-1])["tu_1"]["content"]
    assert "Abgabe A" in result
    # and a failing answer, which does log (the error type only)
    failed = ask(env, question, status(401), thread_id=run.thread_id)
    assert failed.events[-1]["type"] == "error"
    assert caplog.records, "nothing was captured at all"
    logged = caplog.text + "".join(str(r.args) for r in caplog.records)
    for secret in (question, "4711", reply, "0815", result, "Abgabe A", KEY):
        assert secret not in logged


def test_an_empty_refusal_is_not_replayed_in_the_next_question(env: Env) -> None:
    first_run = ask(env, "Was steht an?", stream(stop_reason="refusal"))
    assert first_run.events == [{"type": "notice", "text": chat.DECLINED}]
    assert view(env, first_run.thread_id)[1]["notice"] == chat.DECLINED  # still shown
    second = ask(env, "Und morgen?", sse.answer("Nichts."), thread_id=first_run.thread_id)
    messages = second.bodies[0]["messages"]
    assert_valid(messages)
    assert [m["role"] for m in messages] == ["user"]
    assert all(m["content"] for m in messages)


def test_usage_is_counted_when_the_thread_is_deleted_mid_answer(env: Env) -> None:
    def now() -> datetime:
        return NOW

    with Session(env.engine) as s:
        thread = store.create_thread(s, "Was steht an?", now=NOW)
        assert thread.id is not None
        thread_id = thread.id
        store.add_question(s, thread_id, "Was steht an?", chat.question_blocks("?", NOW), now=NOW)
    script = Script([sse.answer("Nichts.")])

    async def delete_mid_answer() -> list[dict[str, Any]]:
        events = chat.answer(
            env.app, script.client(), env.engine, thread_id, model=MODEL, effort="high", now=now
        )
        seen = [await anext(events)]
        with Session(env.engine) as s:
            assert store.delete_thread(s, thread_id)
        return seen + [event async for event in events]

    seen = anyio.run(delete_mid_answer)
    assert seen[-1] == {"type": "error", "message": chat.DELETED}
    assert chat.DELETED == "This conversation was deleted while Claude was answering."
    assert usage(env) == {
        "answers": 1,
        "input_tokens": 100,
        "output_tokens": 20,
        "cache_read_tokens": 50,
        "cache_write_tokens": 5,
    }


def test_an_answer_with_text_that_was_declined_is_not_replayed(env: Env) -> None:
    first_run = ask(env, "Was steht an?", sse.answer("Hier ist", stop_reason="refusal"))
    assert view(env, first_run.thread_id)[1]["text"] == "Hier ist"  # still shown
    second = ask(env, "Und morgen?", sse.answer("Nichts."), thread_id=first_run.thread_id)
    assert [m["role"] for m in second.bodies[0]["messages"]] == ["user"]


def test_a_cut_off_answer_is_replayed_as_context(env: Env) -> None:
    first_run = ask(env, "Was steht an?", sse.answer("Erstens", stop_reason="max_tokens"))
    second = ask(env, "Weiter?", sse.answer("Zweitens."), thread_id=first_run.thread_id)
    messages = second.bodies[0]["messages"]
    assert_valid(messages)
    assert messages[1] == {"role": "assistant", "content": [{"type": "text", "text": "Erstens"}]}


# --- Stop ---------------------------------------------------------------------------------


def start(env: Env, question: str) -> int:
    with Session(env.engine) as s:
        thread = store.create_thread(s, question, now=NOW)
        assert thread.id is not None
        store.add_question(s, thread.id, question, chat.question_blocks(question, NOW), now=NOW)
        return thread.id


def test_stop_while_waiting_for_anthropic_closes_the_stream_at_once(env: Env) -> None:
    """Stop while Claude thinks (nothing new is shown): cancelling the wait for the next event
    cancels the read itself and closes the response right away, not when the next event arrives,
    so Anthropic stops generating. Nothing is stored or counted, and the loop is over."""
    thread_id = start(env, "Was steht an?")
    hang = sse.hang("Ich schaue ")
    script = Script([hang])
    client = script.client()

    async def stop() -> list[dict[str, Any]]:
        events = chat.answer(
            env.app, client, env.engine, thread_id, model=MODEL, effort="high", now=lambda: NOW
        )
        seen = [await anext(events)]
        with anyio.move_on_after(0.2) as waiting:
            seen.append(await anext(events))
        assert waiting.cancelled_caught
        assert hang.closed and client.is_closed()  # before anything else runs
        return seen + [event async for event in events]

    assert anyio.run(stop) == [{"type": "text", "text": "Ich schaue "}]
    assert [k for k, _ in stored(env, thread_id)] == ["question"]
    assert usage(env)["answers"] == 0 and usage(env)["input_tokens"] == 0


def test_closing_the_loop_closes_the_stream(env: Env) -> None:
    """Stop while the endpoint waits at a line (the loop is closed at its ``yield``)."""
    thread_id = start(env, "Was steht an?")
    hang = sse.hang("Ich schaue ")
    script = Script([hang])
    client = script.client()

    async def close() -> dict[str, Any]:
        events = chat.answer(
            env.app, client, env.engine, thread_id, model=MODEL, effort="high", now=lambda: NOW
        )
        first_event = await anext(events)
        await events.aclose()
        return first_event

    assert anyio.run(close) == {"type": "text", "text": "Ich schaue "}
    assert hang.closed and client.is_closed()
    assert [k for k, _ in stored(env, thread_id)] == ["question"]

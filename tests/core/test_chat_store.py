"""Chat storage (backend/ai/store.py): titles, atomic rounds, history, usage per Vienna month."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from backend.ai import store
from backend.ai.store import Usage
from backend.core.db import make_engine
from backend.core.models import ChatMessage, ChatThread

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # 10:00 in Vienna
MODEL = "claude-opus-5-5"


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    return make_engine(tmp_path / "t.sqlite3")


def question(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": "Asked on Monday"}, {"type": "text", "text": text}]


def tool_use(n: int) -> list[dict[str, Any]]:
    return [
        {"type": "text", "text": "Let me look."},
        {"type": "tool_use", "id": f"t{n}", "name": "deadlines", "input": {}},
    ]


def tool_results(n: int) -> list[dict[str, Any]]:
    return [{"type": "tool_result", "tool_use_id": f"t{n}", "content": "[]"}]


def answer(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": text}]


def ask(s: Session, thread_id: int, text: str, at: datetime = NOW) -> None:
    store.add_question(s, thread_id, text, question(text), now=at)


def tool_round(s: Session, thread_id: int, n: int, at: datetime = NOW) -> None:
    store.add_round(
        s,
        thread_id,
        tool_use(n),
        "Let me look.",
        ["Deadlines"],
        None,
        MODEL,
        Usage(100, 10, 50, 5),
        tool_results(n),
        ends=False,
        now=at,
    )


def final_round(
    s: Session, thread_id: int, text: str, at: datetime = NOW, notice: str | None = None
) -> None:
    store.add_round(
        s,
        thread_id,
        answer(text),
        text,
        [],
        notice,
        MODEL,
        Usage(200, 20, 0, 0),
        None,
        ends=True,
        now=at,
    )


def not_run(n: int) -> list[dict[str, Any]]:
    return [{"type": "tool_result", "tool_use_id": f"t{n}", "content": "Not run", "is_error": True}]


def new_thread(s: Session, text: str = "Was steht an?") -> int:
    thread = store.create_thread(s, text, now=NOW)
    assert thread.id is not None
    return thread.id


# --- titles -------------------------------------------------------------------------------


def test_title_collapses_whitespace() -> None:
    assert store.make_title("  Wann  ist\n meine\tnächste   Prüfung? ") == (
        "Wann ist meine nächste Prüfung?"
    )


def test_title_is_cut_on_a_word_boundary() -> None:
    text = "Welche Abgaben habe ich diese Woche noch offen und wann sind die Prüfungen dazu?"
    title = store.make_title(text)
    assert title == "Welche Abgaben habe ich diese Woche noch offen und wann…"
    assert len(title) <= store.TITLE_LENGTH
    assert store.make_title("x" * 60) == "x" * 60
    assert store.make_title("x" * 80) == "x" * 59 + "…"


def test_create_thread_stores_the_title(engine: Engine) -> None:
    with Session(engine) as s:
        thread = store.create_thread(s, "Was   gibt es\nheute in der Mensa?", now=NOW)
        assert thread.title == "Was gibt es heute in der Mensa?" and thread.updated_at == NOW


# --- rounds and history -------------------------------------------------------------------


def test_history_rebuilds_the_api_messages(engine: Engine) -> None:
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Was steht an?")
        tool_round(s, tid, 1)
        final_round(s, tid, "Nichts.")
        assert store.history(s, tid) == [
            {"role": "user", "content": question("Was steht an?")},
            {"role": "assistant", "content": tool_use(1)},
            {"role": "user", "content": tool_results(1)},
            {"role": "assistant", "content": answer("Nichts.")},
        ]


def test_a_failed_round_stores_nothing(engine: Engine) -> None:
    later = NOW + timedelta(minutes=5)
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Was steht an?")
        broken = [{"type": "tool_result", "tool_use_id": "t1", "content": object()}]
        with pytest.raises(TypeError):
            store.add_round(
                s,
                tid,
                tool_use(1),
                "",
                ["Deadlines"],
                None,
                MODEL,
                Usage(1, 1),
                broken,
                ends=False,
                now=later,
            )
        # the session is still usable
        final_round(s, tid, "Nichts.", at=NOW + timedelta(minutes=6))
    with Session(engine) as s:
        kinds = [m.kind for m in s.exec(select(ChatMessage).order_by(col(ChatMessage.id))).all()]
        assert kinds == ["question", "answer"]
        thread = s.get(ChatThread, tid)
        assert thread is not None and thread.updated_at == NOW + timedelta(minutes=6)
        assert store.usage_month(s, NOW) == {
            "answers": 1,
            "input_tokens": 200,
            "output_tokens": 20,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
        }


def test_unanswered_questions_are_left_out_of_history_but_shown(engine: Engine) -> None:
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Eins")
        final_round(s, tid, "Antwort eins")
        ask(s, tid, "Zwei")  # failed after reading data
        tool_round(s, tid, 2)
        ask(s, tid, "Drei")  # stopped before any round
        ask(s, tid, "Vier")  # being answered now
        messages = store.history(s, tid)
        assert messages == [
            {"role": "user", "content": question("Eins")},
            {"role": "assistant", "content": answer("Antwort eins")},
            {"role": "user", "content": question("Vier")},
        ]
        tool_round(s, tid, 4)  # the turn being answered keeps its rounds
        messages = store.history(s, tid)
        assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant", "user"]
        assert messages[-1]["content"] == tool_results(4)
        final_round(s, tid, "Antwort vier")
        ask(s, tid, "Fünf")
        roles = [m["role"] for m in store.history(s, tid)]
        assert roles == ["user", "assistant", "user", "assistant", "user", "assistant", "user"]
        view = store.thread_view(s, tid)
        assert [(t["role"], t["text"]) for t in view["turns"]] == [
            ("user", "Eins"),
            ("assistant", "Antwort eins"),
            ("user", "Zwei"),
            ("assistant", "Let me look."),
            ("user", "Drei"),
            ("user", "Vier"),
            ("assistant", "Let me look.\n\nAntwort vier"),
            ("user", "Fünf"),
        ]


def test_a_cut_off_answer_is_sent_again_with_its_tool_calls_answered(engine: Engine) -> None:
    """Cut off while calling a tool: the call gets an error result, the partial answer stays as
    context, and the error result and the next question are one user message."""
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Eins")
        store.add_round(
            s,
            tid,
            tool_use(1),
            "Let me look.",
            [],
            "Cut off.",
            MODEL,
            Usage(100, 32_000),
            not_run(1),
            ends=True,
            now=NOW,
        )
        assert store.usage_month(s, NOW)["answers"] == 1
        ask(s, tid, "Zwei")
        assert store.history(s, tid) == [
            {"role": "user", "content": question("Eins")},
            {"role": "assistant", "content": tool_use(1)},
            {"role": "user", "content": not_run(1) + question("Zwei")},
        ]
        kinds = [m.kind for m in s.exec(select(ChatMessage).order_by(col(ChatMessage.id))).all()]
        assert kinds == ["question", "answer", "not_run", "question"]
        turn = store.thread_view(s, tid)["turns"][1]
        assert (turn["text"], turn["tools"], turn["notice"]) == ("Let me look.", [], "Cut off.")


@pytest.mark.parametrize("with_tool_call", [False, True])
def test_a_declined_answer_is_never_sent_again(engine: Engine, with_tool_call: bool) -> None:
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Eins")
        final_round(s, tid, "Antwort eins")
        ask(s, tid, "Zwei")
        tool_round(s, tid, 2)
        blocks = tool_use(3) if with_tool_call else answer("Teil")
        store.add_round(
            s,
            tid,
            blocks,
            "Teil",
            [],
            "Declined.",
            MODEL,
            Usage(100, 5),
            not_run(3) if with_tool_call else None,
            ends=True,
            refused=True,
            now=NOW,
        )
        assert store.usage_month(s, NOW)["answers"] == 2
        ask(s, tid, "Drei")
        assert store.history(s, tid) == [
            {"role": "user", "content": question("Eins")},
            {"role": "assistant", "content": answer("Antwort eins")},
            {"role": "user", "content": question("Drei")},
        ]
        turn = store.thread_view(s, tid)["turns"][3]
        assert turn["role"] == "assistant" and turn["notice"] == "Declined."
        assert turn["text"] == "Let me look.\n\nTeil"


def test_a_round_that_goes_on_needs_its_tool_results(engine: Engine) -> None:
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Eins")
        with pytest.raises(ValueError, match="results of its tools"):
            store.add_round(
                s, tid, tool_use(1), "", [], None, MODEL, Usage(1, 1), None, ends=False, now=NOW
            )
        kinds = [m.kind for m in s.exec(select(ChatMessage)).all()]
        assert kinds == ["question"]
        assert store.usage_month(s, NOW)["input_tokens"] == 0


def test_view_joins_the_rounds_of_an_answer(engine: Engine) -> None:
    with Session(engine) as s:
        tid = new_thread(s, "Was steht an?")
        ask(s, tid, "Was steht an?")
        tool_round(s, tid, 1)
        tool_round(s, tid, 2, at=NOW + timedelta(seconds=5))
        final_round(s, tid, "Nichts.", at=NOW + timedelta(seconds=9), notice="Cut off.")
        assert store.thread_view(s, tid) == {
            "id": tid,
            "title": "Was steht an?",
            "turns": [
                {"role": "user", "text": "Was steht an?", "at": "2030-10-07T10:00:00+02:00"},
                {
                    "role": "assistant",
                    "text": "Let me look.\n\nLet me look.\n\nNichts.",
                    "tools": ["Deadlines"],
                    "notice": "Cut off.",
                    "at": "2030-10-07T10:00:09+02:00",
                },
            ],
        }


def test_unknown_thread(engine: Engine) -> None:
    with Session(engine) as s:
        with pytest.raises(store.NoSuchThread):
            ask(s, 99, "Hallo")
        with pytest.raises(store.NoSuchThread):
            store.thread_view(s, 99)
        assert store.delete_thread(s, 99) is False


def test_threads_are_listed_most_recent_first(engine: Engine) -> None:
    with Session(engine) as s:
        ids: list[int] = []
        for n in range(store.MAX_THREADS + 2):
            thread = store.create_thread(s, f"Frage {n}", now=NOW + timedelta(minutes=n))
            assert thread.id is not None
            ids.append(thread.id)
        ask(s, ids[0], "Noch was", at=NOW + timedelta(days=1))
        listed = store.list_threads(s)
        assert len(listed) == store.MAX_THREADS
        assert listed[0] == {
            "id": ids[0],
            "title": "Frage 0",
            "updated_at": "2030-10-08T10:00:00+02:00",
        }
        assert [t["id"] for t in listed[1:3]] == [ids[-1], ids[-2]]


# --- usage --------------------------------------------------------------------------------


def test_usage_month_follows_vienna_and_survives_a_delete(engine: Engine) -> None:
    october = datetime(2030, 10, 31, 22, 30, tzinfo=UTC)  # 23:30 in Vienna, still October
    november = datetime(2030, 10, 31, 23, 30, tzinfo=UTC)  # 00:30 on 1 November in Vienna
    with Session(engine) as s:
        tid = new_thread(s)
        ask(s, tid, "Eins", at=october)
        tool_round(s, tid, 1, at=october)
        final_round(s, tid, "Antwort", at=october)
        other = new_thread(s)
        ask(s, other, "Zwei", at=november)
        final_round(s, other, "Antwort", at=november)
        assert store.usage_month(s, datetime(2030, 10, 1, 12, tzinfo=UTC)) == {
            "answers": 1,
            "input_tokens": 300,
            "output_tokens": 30,
            "cache_read_tokens": 50,
            "cache_write_tokens": 5,
        }
        in_november = datetime(2030, 10, 31, 23, 0, tzinfo=UTC)  # midnight in Vienna
        assert store.usage_month(s, in_november)["input_tokens"] == 200
        assert store.delete_thread(s, tid) is True
        assert store.delete_thread(s, tid) is False
        assert store.usage_month(s, october)["input_tokens"] == 300
        assert store.usage_month(s, october)["answers"] == 1
    with Session(engine) as s:
        left = s.exec(select(ChatMessage)).all()
        assert {m.thread_id for m in left} == {other}
        assert json.loads(left[0].content) == question("Zwei")

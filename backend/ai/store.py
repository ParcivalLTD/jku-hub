"""Chat threads in the local database (contract: docs/api.md, "Chat").

Every message keeps its API content blocks exactly as sent or returned, so ``history`` can rebuild
the ``messages`` list for the next request. A question is one turn: the question, then one or more
rounds (an assistant message, and a ``tool_results`` user message when the model read data).

History rule for unanswered questions: a turn is answered when its last message is an assistant
message without ``tool_use`` blocks. ``history`` leaves out every unanswered turn (a failed or
stopped question, with any rounds it got through) except the last turn, which is the one being
answered: call it after ``add_question``. So the API never gets two user messages in a row or a
``tool_use`` without its result. ``thread_view`` still shows unanswered questions.

Usage is counted in ``ChatUsage`` (one row per Vienna calendar month) in the same transaction as
the round, so deleting a thread keeps what it cost.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, col, delete, select

from backend.api.serialize import VIENNA, iso
from backend.core.models import ChatMessage, ChatThread, ChatUsage, to_db

TITLE_LENGTH = 60
MAX_THREADS = 100
_SPACE = re.compile(r"\s+")


class NoSuchThread(LookupError):
    """The thread does not exist (any more): it may have been deleted meanwhile."""


@dataclass(frozen=True)
class Usage:
    """Tokens of one API response (the SDK's ``cache_creation_input_tokens`` is cache_write)."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


def make_title(question: str) -> str:
    """Whitespace collapsed, at most TITLE_LENGTH characters, cut at a word boundary with "…"."""
    text = _SPACE.sub(" ", question).strip()
    if len(text) <= TITLE_LENGTH:
        return text
    cut = text[: TITLE_LENGTH - 1]
    if text[TITLE_LENGTH - 1] != " " and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip() + "…"


def create_thread(session: Session, title: str, *, now: datetime) -> ChatThread:
    """A new thread; ``title`` is the first question (shortened by ``make_title``)."""
    thread = ChatThread(title=make_title(title), created_at=to_db(now), updated_at=to_db(now))
    session.add(thread)
    session.commit()
    session.refresh(thread)
    return thread


def add_question(
    session: Session,
    thread_id: int,
    text: str,
    content_blocks: list[dict[str, Any]],
    *,
    now: datetime,
) -> ChatMessage:
    """Stores a question: ``text`` for the UI, ``content_blocks`` exactly as sent to the API."""
    thread = _thread(session, thread_id)
    message = ChatMessage(
        thread_id=thread_id,
        role="user",
        kind="question",
        content=json.dumps(content_blocks, ensure_ascii=False),
        text=text,
        created_at=to_db(now),
    )
    thread.updated_at = to_db(now)
    session.add(message)
    session.add(thread)
    session.commit()
    session.refresh(message)
    return message


def add_round(
    session: Session,
    thread_id: int,
    assistant_blocks: list[dict[str, Any]],
    text: str,
    tools: list[str],
    notice: str | None,
    model: str,
    usage: Usage,
    tool_results_blocks: list[dict[str, Any]] | None,
    *,
    now: datetime,
) -> None:
    """Stores one model response and the tool results sent back for it, all or nothing.

    ``text`` and ``tools`` (labels) are this round's; ``thread_view`` joins the rounds of a
    question. ``tool_results_blocks`` is None for the round that ends the answer, which counts as
    one answer in the month's usage. The tokens of every round count.
    """
    thread = _thread(session, thread_id)
    try:
        session.add(
            ChatMessage(
                thread_id=thread_id,
                role="assistant",
                kind="answer",
                content=json.dumps(assistant_blocks, ensure_ascii=False),
                text=text,
                tools=json.dumps(tools, ensure_ascii=False),
                notice=notice,
                model=model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cache_write_tokens=usage.cache_write_tokens,
                created_at=to_db(now),
            )
        )
        if tool_results_blocks is not None:
            session.add(
                ChatMessage(
                    thread_id=thread_id,
                    role="user",
                    kind="tool_results",
                    content=json.dumps(tool_results_blocks, ensure_ascii=False),
                    text="",
                    created_at=to_db(now),
                )
            )
        _count(session, usage, answers=1 if tool_results_blocks is None else 0, now=now)
        thread.updated_at = to_db(now)
        session.add(thread)
        session.commit()
    except BaseException:
        session.rollback()
        raise


def record_usage(session: Session, usage: Usage, *, answered: bool, now: datetime) -> None:
    """Counts the tokens of a response whose thread is gone (``answered``: it ended the answer)."""
    _count(session, usage, answers=int(answered), now=now)
    session.commit()


def _count(session: Session, usage: Usage, *, answers: int, now: datetime) -> None:
    counts = {
        "answers": answers,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_read_tokens": usage.cache_read_tokens,
        "cache_write_tokens": usage.cache_write_tokens,
    }
    upsert = insert(ChatUsage).values(month=_month(now), **counts)
    session.exec(
        upsert.on_conflict_do_update(
            index_elements=["month"],
            set_={k: getattr(ChatUsage, k) + upsert.excluded[k] for k in counts},
        )
    )


def history(session: Session, thread_id: int) -> list[dict[str, Any]]:
    """The API ``messages`` list of a thread (see the module docstring for unanswered turns)."""
    turns: list[list[ChatMessage]] = []
    for m in _messages(session, thread_id):
        if m.kind == "question" or not turns:
            turns.append([])
        turns[-1].append(m)
    out: list[dict[str, Any]] = []
    for n, turn in enumerate(turns):
        if n == len(turns) - 1 or _answered(turn):
            out += [{"role": m.role, "content": json.loads(m.content)} for m in turn]
    return out


def thread_view(session: Session, thread_id: int) -> dict[str, Any]:
    """``ChatThread``: questions and answers; the rounds of one answer are one assistant turn."""
    thread = _thread(session, thread_id)
    turns: list[dict[str, Any]] = []
    for m in _messages(session, thread_id):
        if m.kind == "question":
            turns.append({"role": "user", "text": m.text, "at": iso(m.created_at)})
        elif m.kind == "answer":
            last = turns[-1] if turns else None
            if last is None or last["role"] != "assistant":
                last = {"role": "assistant", "text": "", "tools": [], "notice": None, "at": None}
                turns.append(last)
            if m.text:
                last["text"] = f"{last['text']}\n\n{m.text}" if last["text"] else m.text
            last["tools"] += [t for t in json.loads(m.tools) if t not in last["tools"]]
            last["notice"] = m.notice or last["notice"]
            last["at"] = iso(m.created_at)
    return {"id": thread.id, "title": thread.title, "turns": turns}


def list_threads(session: Session) -> list[dict[str, Any]]:
    """``ChatThreadInfo[]``, most recently used first, at most MAX_THREADS."""
    rows = session.exec(
        select(ChatThread)
        .order_by(col(ChatThread.updated_at).desc(), col(ChatThread.id).desc())
        .limit(MAX_THREADS)
    ).all()
    return [{"id": t.id, "title": t.title, "updated_at": iso(t.updated_at)} for t in rows]


def delete_thread(session: Session, thread_id: int) -> bool:
    """Deletes a thread and its messages (not the month's usage). False: no such thread."""
    thread = session.get(ChatThread, thread_id)
    if thread is None:
        return False
    session.exec(delete(ChatMessage).where(col(ChatMessage.thread_id) == thread_id))
    session.delete(thread)
    session.commit()
    return True


def usage_month(session: Session, now: datetime) -> dict[str, int]:
    """This calendar month in Europe/Vienna, over all threads, deleted ones too."""
    row = session.get(ChatUsage, _month(now)) or ChatUsage(month=_month(now))
    return {
        "answers": row.answers,
        "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens,
        "cache_read_tokens": row.cache_read_tokens,
        "cache_write_tokens": row.cache_write_tokens,
    }


def _month(now: datetime) -> str:
    return to_db(now).astimezone(VIENNA).strftime("%Y-%m")


def _thread(session: Session, thread_id: int) -> ChatThread:
    thread = session.get(ChatThread, thread_id)
    if thread is None:
        raise NoSuchThread(thread_id)
    return thread


def _messages(session: Session, thread_id: int) -> list[ChatMessage]:
    query = select(ChatMessage).where(ChatMessage.thread_id == thread_id)
    return list(session.exec(query.order_by(col(ChatMessage.id))).all())


def _answered(turn: list[ChatMessage]) -> bool:
    last = turn[-1]
    blocks = json.loads(last.content)
    # empty content (a refusal with no blocks) is never replayed: the API rejects it
    return (
        last.kind == "answer"
        and bool(blocks)
        and not any(block.get("type") == "tool_use" for block in blocks)
    )

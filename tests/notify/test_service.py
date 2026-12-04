"""Notification runs: baseline, dedupe, retries, error handling, and the real ntfy sender."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from backend.core.db import get_state, make_engine
from backend.core.models import (
    Change,
    ConnectorState,
    Deadline,
    Notification,
    StoredFact,
)
from backend.notify import service
from backend.notify.ntfy import NotifyError, make_sender
from backend.notify.rules import DASH, Message
from backend.notify.service import Summary, load_snapshot, run_notifications

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)
URL = "https://ntfy.example.org/jkuhub-7f3a9c0d1e2b"
TOKEN = "tk_s3cr3tT0k3nV4lu3"


@dataclass(frozen=True)
class Config:
    ntfy_url: str | None = URL
    ntfy_details: bool = False
    ntfy_allow_public: bool = False


ON = Config()


class Phone:
    """A sender that records what it delivered, or fails while ``fail`` is set."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.got: list[Message] = []
        self.attempts: list[str] = []

    def __call__(self, message: Message) -> None:
        self.attempts.append(message.key)
        if self.fail is not None:
            raise self.fail
        self.got.append(message)


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "notify.sqlite3")
    yield engine
    engine.dispose()


def run(engine: Engine, sender: Any, *, now: datetime = NOW, settings: Config = ON) -> Summary:
    with Session(engine) as s:
        return run_notifications(s, now, settings, sender)


def add(engine: Engine, *rows: Any) -> None:
    with Session(engine) as s:
        for row in rows:
            s.add(row)
        s.commit()


def grade(title: str = "Algorithmen", value: str = "gut (2)", at: datetime = NOW) -> Change:
    return Change(
        kind="added",
        item_type="grade",
        item_id=1,
        title=title,
        detected_at=at,
        new={"grade": value},
    )


def deadline(hours: float, source_id: str = "1", **values: Any) -> Deadline:
    return Deadline(
        source="moodle",
        source_id=source_id,
        first_seen_at=NOW,
        updated_at=NOW,
        content_hash="",
        title="Abgabe Übung 3",
        due=NOW + timedelta(hours=hours),
        moodle_open=True,
        url="https://moodle.jku.at/jku/mod/assign/view.php?id=4711",
        **values,
    )


def rows(engine: Engine) -> dict[str, Notification]:
    with Session(engine) as s:
        return {n.kind: n for n in s.exec(select(Notification).order_by(col(Notification.id)))}


def state(engine: Engine, key: str) -> str | None:
    with Session(engine) as s:
        return get_state(s, key)


def baseline(engine: Engine) -> None:
    assert run(engine, Phone()).baseline


# -- switching on -----------------------------------------------------------------------------


def test_nothing_happens_without_a_target(engine: Engine) -> None:
    add(engine, grade())
    phone = Phone()
    assert run(engine, phone, settings=Config(ntfy_url=None)) == Summary()
    assert run(engine, phone, settings=Config(ntfy_url="")) == Summary()
    assert phone.attempts == [] and rows(engine) == {}
    assert state(engine, service.BASELINE) is None


def test_refused_target_changes_nothing(engine: Engine) -> None:
    add(engine, grade())
    phone = Phone()
    summary = run(engine, phone, settings=Config(ntfy_url="https://ntfy.sh/jkuhub-x"))
    assert summary.last_error is not None and "ntfy.sh" in summary.last_error
    assert "jkuhub-x" not in summary.last_error
    assert phone.attempts == [] and rows(engine) == {}
    assert state(engine, service.BASELINE) is None
    allowed = Config(ntfy_url="https://ntfy.sh/jkuhub-x", ntfy_allow_public=True)
    assert run(engine, phone, settings=allowed).baseline


def test_first_run_records_everything_due_without_sending(engine: Engine) -> None:
    add(engine, grade(), deadline(hours=5))
    phone = Phone()
    summary = run(engine, phone)
    assert summary == Summary(skipped=2, baseline=True)
    assert phone.attempts == []
    recorded = rows(engine)
    assert set(recorded) == {"change:1", f"due6:1:{(NOW + timedelta(hours=5)).isoformat()}"}
    assert all(r.sent_at is None for r in recorded.values())
    assert state(engine, service.BASELINE) == NOW.isoformat()
    # and they stay quiet afterwards
    assert run(engine, phone, now=NOW + timedelta(minutes=10)) == Summary(skipped=2)
    assert phone.attempts == []


def test_first_run_with_nothing_due_still_counts_as_the_baseline(engine: Engine) -> None:
    phone = Phone()
    assert run(engine, phone) == Summary(baseline=True)
    add(engine, grade())
    assert run(engine, phone) == Summary(sent=1)
    assert [m.key for m in phone.got] == ["change:1"]


# -- sending and dedupe -----------------------------------------------------------------------


def test_each_key_is_sent_once(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade(), deadline(hours=30))
    phone = Phone()
    assert run(engine, phone) == Summary(sent=2)
    # high priority first
    assert [m.key for m in phone.got] == [
        "change:1",
        f"due48:1:{(NOW + timedelta(hours=30)).isoformat()}",
    ]
    for minutes in (5, 60, 600):
        assert run(engine, phone, now=NOW + timedelta(minutes=minutes)) == Summary(skipped=2)
    assert len(phone.got) == 2
    recorded = rows(engine)
    assert recorded["change:1"].sent_at == NOW
    assert recorded["change:1"].title == "New grade"
    assert recorded["change:1"].created_at == NOW
    assert state(engine, service.LAST_SENT) == NOW.isoformat()
    # 25 hours later the same deadline is due in 5 hours: a new reminder
    later = run(engine, phone, now=NOW + timedelta(hours=25))
    assert later == Summary(sent=1, skipped=1)
    assert phone.got[-1].title == "Deadline in 6 hours"


def test_details_setting_is_applied(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade("Algorithmen", "sehr gut (1)"), grade("Logik", "gut (2)"))
    phone = Phone()
    run(engine, phone, settings=Config(ntfy_details=False))
    assert all("Algorithmen" not in m.body and "sehr gut" not in m.body for m in phone.got)
    add(engine, grade("Statistik", "genügend (4)"))
    run(engine, phone, settings=Config(ntfy_details=True))
    assert phone.got[-1].body == f"Statistik {DASH} genügend (4)"
    assert rows(engine)["change:3"].body == f"Statistik {DASH} genügend (4)"


def test_old_changes_are_old_news(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade(at=NOW - timedelta(days=8)), grade("Logik", at=NOW - timedelta(days=6)))
    phone = Phone()
    assert run(engine, phone) == Summary(sent=1)
    assert [m.key for m in phone.got] == ["change:2"]


def test_login_needed_once_per_expiry(engine: Engine) -> None:
    baseline(engine)
    phone = Phone()
    connector = ConnectorState(
        name="kusss-ical",
        health="auth_required",
        last_success_at=NOW - timedelta(days=1),
        last_error_at=NOW - timedelta(minutes=1),
    )
    add(engine, connector)
    assert run(engine, phone) == Summary(sent=1)
    # every failed sync moves last_error_at: still the same expiry
    for hours in (1, 2, 3):
        with Session(engine) as s:
            row = s.get(ConnectorState, "kusss-ical")
            assert row is not None
            row.last_error_at = NOW + timedelta(hours=hours)
            s.add(row)
            s.commit()
        assert run(engine, phone, now=NOW + timedelta(hours=hours, minutes=1)).sent == 0
    # it works again, then expires again: a new message
    with Session(engine) as s:
        row = s.get(ConnectorState, "kusss-ical")
        assert row is not None
        row.last_success_at = NOW + timedelta(hours=5)
        row.last_error_at = NOW + timedelta(hours=9)
        s.add(row)
        s.commit()
    assert run(engine, phone, now=NOW + timedelta(hours=10)).sent == 1
    assert [m.title for m in phone.got] == ["JKU login needed", "JKU login needed"]


def test_term_fact_is_read(engine: Engine) -> None:
    baseline(engine)
    terms = [
        {
            "term": "2031S",
            "periods": [{"kind": "mainRegistration", "start": "2030-10-07", "end": "2030-12-01"}],
        }
    ]
    add(engine, StoredFact(key="myjku:terms", value=terms, updated_at=NOW))
    phone = Phone()
    assert run(engine, phone) == Summary(sent=1)
    assert phone.got[0].key == "term:2031S:mainRegistration:start"


def test_snapshot_includes_the_deadline_of_a_change_far_ahead(engine: Engine) -> None:
    add(engine, deadline(hours=24 * 60))
    add(
        engine,
        Change(
            kind="added",
            item_type="deadline",
            item_id=1,
            title="Abgabe",
            detected_at=NOW,
            new={"due": (NOW + timedelta(days=60)).isoformat()},
        ),
    )
    with Session(engine) as s:
        snapshot = load_snapshot(s, NOW)
        assert [d.id for d in snapshot.deadlines] == [1]
    baseline_phone = Phone()
    assert run(engine, baseline_phone).baseline
    add(engine, deadline(hours=24 * 61, source_id="2"))
    add(
        engine,
        Change(kind="added", item_type="deadline", item_id=2, title="Abgabe 2", detected_at=NOW),
    )
    phone = Phone()
    run(engine, phone)
    assert phone.got[0].click == "https://moodle.jku.at/jku/mod/assign/view.php?id=4711"


# -- failures and retries ---------------------------------------------------------------------


def test_a_failing_message_is_retried_three_times_then_dropped(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade())
    phone = Phone(fail=NotifyError("ntfy server ntfy.example.org answered HTTP 500: server error"))
    results = [run(engine, phone, now=NOW + timedelta(minutes=i)) for i in range(6)]
    assert phone.attempts == ["change:1"] * 4  # the first attempt and 3 retries
    assert [r.failed for r in results] == [1, 1, 1, 1, 0, 0]
    assert [r.skipped for r in results] == [0, 0, 0, 0, 1, 1]
    assert results[3].last_error is not None and "gave up" in results[3].last_error
    assert json.loads(state(engine, service.RETRIES) or "") == {}
    last_error = state(engine, service.LAST_ERROR)
    assert last_error is not None and "HTTP 500" in last_error and "gave up" in last_error
    assert rows(engine)["change:1"].sent_at is None
    assert state(engine, service.LAST_SENT) is None
    # the server works again: the dropped message stays dropped
    phone.fail = None
    assert run(engine, phone, now=NOW + timedelta(minutes=10)) == Summary(skipped=1)
    assert phone.got == []


def test_a_retry_that_works_is_recorded_as_sent(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade())
    phone = Phone(fail=NotifyError("ntfy server ntfy.example.org unreachable (ConnectError)"))
    first = run(engine, phone)
    assert (first.failed, first.sent) == (1, 0)
    assert json.loads(state(engine, service.RETRIES) or "") == {"change:1": 1}
    assert state(engine, service.LAST_ERROR) is not None
    phone.fail = None
    assert run(engine, phone, now=NOW + timedelta(minutes=5)) == Summary(sent=1)
    recorded = rows(engine)
    assert recorded["change:1"].sent_at == NOW + timedelta(minutes=5)
    assert recorded["change:1"].created_at == NOW
    assert json.loads(state(engine, service.RETRIES) or "") == {}
    assert state(engine, service.LAST_ERROR) is None  # a clean delivery clears the error
    assert state(engine, service.LAST_SENT) == (NOW + timedelta(minutes=5)).isoformat()
    assert run(engine, phone, now=NOW + timedelta(minutes=10)) == Summary(skipped=1)
    assert len(phone.got) == 1


def test_first_failure_ends_the_run_without_using_up_retries(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade("A"), grade("B"), grade("C"))
    phone = Phone(fail=NotifyError("ntfy server ntfy.example.org unreachable (ConnectError)"))
    summary = run(engine, phone)
    assert (summary.failed, summary.deferred, summary.sent) == (1, 2, 0)
    assert phone.attempts == ["change:1"]
    assert set(rows(engine)) == {"change:1"}  # the others are not recorded: still fresh
    phone.fail = None
    assert run(engine, phone, now=NOW + timedelta(minutes=5)) == Summary(sent=3)
    # fresh messages first, the retry last
    assert [m.key for m in phone.got] == ["change:2", "change:3", "change:1"]


def test_unexpected_sender_errors_never_raise_or_leak(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade())
    phone = Phone(fail=RuntimeError(f"boom {URL} Bearer {TOKEN}"))
    summary = run(engine, phone)
    assert summary.failed == 1
    assert summary.last_error == "internal error (RuntimeError)"
    assert state(engine, service.LAST_ERROR) == "internal error (RuntimeError)"


def test_a_retry_that_is_no_longer_due_is_dropped(engine: Engine) -> None:
    baseline(engine)
    add(engine, deadline(hours=5))
    phone = Phone(fail=NotifyError("ntfy server ntfy.example.org answered HTTP 502: server error"))
    assert run(engine, phone).failed == 1
    with Session(engine) as s:
        row = s.get(Deadline, 1)
        assert row is not None
        row.done = True
        s.add(row)
        s.commit()
    phone.fail = None
    assert run(engine, phone, now=NOW + timedelta(minutes=5)) == Summary()
    assert phone.got == []
    assert json.loads(state(engine, service.RETRIES) or "") == {}


# -- with the real ntfy sender ----------------------------------------------------------------


def test_end_to_end_through_ntfy(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade("Algorithmen", "sehr gut (1)"))
    seen: list[httpx.Request] = []

    def server(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "x"})

    with httpx.Client(transport=httpx.MockTransport(server)) as client:
        assert run(engine, make_sender(URL, TOKEN, client)) == Summary(sent=1)
    (request,) = seen
    assert str(request.url) == URL
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert request.headers["Title"] == "New grade"
    assert request.headers["Priority"] == "high"
    assert b"Algorithmen" not in request.content and b"sehr gut" not in request.content


def test_server_errors_are_stored_without_token_topic_or_text(engine: Engine) -> None:
    baseline(engine)
    add(engine, grade("Algorithmen", "sehr gut (1)"))

    def server(request: httpx.Request) -> httpx.Response:
        echo = f"{request.url} {request.headers.get('authorization')} {request.content!r}"
        return httpx.Response(403, text=echo)

    with httpx.Client(transport=httpx.MockTransport(server)) as client:
        summary = run(engine, make_sender(URL, TOKEN, client), settings=Config(ntfy_details=True))
    stored = state(engine, service.LAST_ERROR)
    assert summary.last_error == stored
    assert stored is not None and "HTTP 403" in stored
    for secret in (TOKEN, "jkuhub-7f3a9c0d1e2b", "Algorithmen", "sehr gut"):
        assert secret not in stored

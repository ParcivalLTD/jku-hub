"""Change detection: what counts as cancelled, moved, new, and what must never be reported."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from backend.connectors.base import (
    DeadlineItem,
    EventItem,
    NormalizedItem,
    SnapshotScope,
    SourceChanged,
    SyncResult,
)
from backend.core.db import make_engine
from backend.core.diff import Differ, SuspiciousSnapshot
from backend.core.models import Change, CourseEvent, Deadline

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)
KUSSS = "kusss-ical"


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "t.sqlite3")
    yield engine
    engine.dispose()


def event(n: int, hours: float = 24, location: str | None = "HS 1") -> EventItem:
    start = NOW + timedelta(hours=hours + n)
    return EventItem(
        source=KUSSS,
        source_id=f"uid-{n}",
        uid=f"uid-{n}",
        kind="course",
        title=f"Course {n}",
        start=start,
        end=start + timedelta(minutes=90),
        location=location,
    )


def deadline(n: int, source: str = "moodle-ajax", hours: float = 48, **kw: Any) -> DeadlineItem:
    return DeadlineItem(
        source=source, source_id=str(n), title=f"Task {n}", due=NOW + timedelta(hours=hours), **kw
    )


def sync(
    engine: Engine,
    items: list[Any],
    *scopes: SnapshotScope,
    baseline: bool = False,
    now: datetime = NOW,
    accept: bool = False,
) -> list[tuple[str, str]]:
    """Apply one result; return the changes it produced as (kind, title)."""
    with Session(engine) as s:
        before = {c.id for c in s.exec(select(Change)).all()}
        typed: list[NormalizedItem] = list(items)
        Differ(s, now, baseline=baseline, accept_removals=accept).apply(
            SyncResult(items=typed, snapshots=list(scopes))
        )
        s.commit()
        new = [c for c in s.exec(select(Change).order_by(Change.id)).all() if c.id not in before]  # type: ignore[arg-type]
        return [(c.kind, c.title) for c in new]


def events_scope(now: datetime = NOW) -> SnapshotScope:
    return SnapshotScope("event", KUSSS, window_start=now)


def one(engine: Engine, model: Any, **where: Any) -> Any:
    with Session(engine) as s:
        query = select(model)
        for key, value in where.items():
            query = query.where(getattr(model, key) == value)
        return s.exec(query).one()


# --- events ------------------------------------------------------------------------------------


def test_first_sync_is_silent_then_additions_are_reported(engine: Engine) -> None:
    assert sync(engine, [event(1)], events_scope(), baseline=True) == []
    assert sync(engine, [event(1), event(2)], events_scope()) == [("added", "Course 2")]


def test_unchanged_sync_reports_nothing(engine: Engine) -> None:
    sync(engine, [event(1)], events_scope(), baseline=True)
    assert sync(engine, [event(1)], events_scope()) == []


def test_move_and_room_change(engine: Engine) -> None:
    sync(engine, [event(1)], events_scope(), baseline=True)
    moved = replace(event(1, hours=30), location="K 034D")
    assert sync(engine, [moved], events_scope()) == [
        ("moved", "Course 1"),
        ("room_changed", "Course 1"),
    ]
    change = one(engine, Change, kind="room_changed")
    assert change.old == {"location": "HS 1"} and change.new == {"location": "K 034D"}


def test_disappearing_future_event_is_removed_and_can_come_back(engine: Engine) -> None:
    sync(engine, [event(1), event(2)], events_scope(), baseline=True)
    assert sync(engine, [event(1)], events_scope()) == [("removed", "Course 2")]
    assert sync(engine, [event(1)], events_scope()) == []  # reported once
    assert sync(engine, [event(1), event(2)], events_scope()) == [("restored", "Course 2")]
    assert one(engine, CourseEvent, source_id="uid-2").removed_at is None


def test_last_event_of_the_feed_can_be_cancelled(engine: Engine) -> None:
    sync(engine, [event(1), event(900)], events_scope(), baseline=True)
    assert sync(engine, [event(1)], events_scope()) == [("removed", "Course 900")]


def test_past_events_leaving_the_feed_are_not_cancelled(engine: Engine) -> None:
    sync(engine, [event(1)], events_scope(), baseline=True)
    later = NOW + timedelta(days=10)
    assert sync(engine, [event(500)], events_scope(later), now=later) == [("added", "Course 500")]


def test_without_a_complete_snapshot_nothing_is_removed(engine: Engine) -> None:
    sync(engine, [event(1), event(2)], baseline=True)
    assert sync(engine, [event(1)]) == []


def test_mass_disappearance_is_not_believed(engine: Engine) -> None:
    everything = [event(n) for n in range(20)]
    sync(engine, everything, events_scope(), baseline=True)
    with pytest.raises(SuspiciousSnapshot):
        sync(engine, everything[:5], events_scope())
    with Session(engine) as s:
        assert all(e.removed_at is None for e in s.exec(select(CourseEvent)).all())
        assert s.exec(select(Change)).all() == []
    assert len(sync(engine, everything[:5], events_scope(), accept=True)) == 15


def test_duplicate_ids_are_a_format_error(engine: Engine) -> None:
    with pytest.raises(SourceChanged):
        sync(engine, [event(1), event(1)])


def test_naive_datetimes_are_refused(engine: Engine) -> None:
    naive = replace(event(1), start=datetime(2030, 10, 8, 10, 0))
    with pytest.raises(ValueError, match="naive"):
        sync(engine, [naive])


# --- deadlines -----------------------------------------------------------------------------------

AJAX = SnapshotScope("deadline", "moodle-ajax", NOW, NOW + timedelta(days=180))
ICAL = SnapshotScope("deadline", "moodle-ical", NOW, NOW + timedelta(days=55))


def test_both_moodle_views_merge_into_one_deadline(engine: Engine) -> None:
    sync(engine, [deadline(1, "moodle-ical", lva_nrs=("123.456",))], ICAL, baseline=True)
    sync(engine, [deadline(1, url="https://moodle.jku.at/x", course_name="C")], AJAX, baseline=True)
    row = one(engine, Deadline)
    assert (row.in_ical, row.moodle_open, row.lva_nrs) == (True, True, ["123.456"])
    assert row.url == "https://moodle.jku.at/x"


def test_submitted_work_leaves_the_timeline_but_is_not_removed(engine: Engine) -> None:
    sync(engine, [deadline(1, "moodle-ical")], ICAL, baseline=True)
    sync(engine, [deadline(1)], AJAX, baseline=True)
    assert sync(engine, [], AJAX) == []
    row = one(engine, Deadline)
    assert row.moodle_open is False and row.removed_at is None


def test_deadline_gone_from_both_views_is_removed(engine: Engine) -> None:
    sync(engine, [deadline(1, "moodle-ical")], ICAL, baseline=True)
    sync(engine, [deadline(1)], AJAX, baseline=True)
    assert sync(engine, [], ICAL) == []  # still in the timeline
    assert sync(engine, [], AJAX) == [("removed", "Task 1")]


def test_export_never_overrides_the_timeline_due_date(engine: Engine) -> None:
    sync(engine, [deadline(1, hours=72)], AJAX, baseline=True)  # personal extension
    for _ in range(2):
        assert sync(engine, [deadline(1, "moodle-ical", hours=48)], ICAL) == []
        assert sync(engine, [deadline(1, hours=72)], AJAX) == []


def test_moved_deadline_is_reported_and_local_flags_survive(engine: Engine) -> None:
    sync(engine, [deadline(1)], AJAX, baseline=True)
    with Session(engine) as s:
        row = s.exec(select(Deadline)).one()
        row.done = True
        s.add(row)
        s.commit()
    assert sync(engine, [deadline(1, hours=60)], AJAX) == [("moved", "Task 1")]
    assert one(engine, Deadline).done is True


def test_deadline_beyond_the_export_window_is_kept(engine: Engine) -> None:
    sync(engine, [deadline(1, "moodle-ical", hours=24 * 58)], ICAL, baseline=True)
    assert sync(engine, [], ICAL) == []


def test_meetings_are_stored_but_never_reported_as_deadline_changes(engine: Engine) -> None:
    """Zoom meetings appear in Moodle's timeline like deadlines (12 of 16 entries, live)."""
    sync(engine, [deadline(9)], AJAX, baseline=True)
    assert sync(engine, [deadline(9), deadline(1, module="meeting")], AJAX) == []
    assert sync(engine, [deadline(9), deadline(1, module="meeting", hours=60)], AJAX) == []
    assert sync(engine, [deadline(9)], AJAX) == []
    assert one(engine, Deadline, source_id="1").module == "meeting"


def test_export_entry_becomes_a_meeting_once_the_timeline_identifies_it(engine: Engine) -> None:
    sync(engine, [deadline(1, "moodle-ical")], ICAL, baseline=True)
    sync(engine, [deadline(1, module="meeting")], AJAX, baseline=True)
    sync(engine, [deadline(1, "moodle-ical")], ICAL)
    assert one(engine, Deadline).module == "meeting"

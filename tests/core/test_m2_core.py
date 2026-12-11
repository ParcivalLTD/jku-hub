"""Milestone 2: migration of an existing database, and changes to grades, exams and activities."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from backend.connectors.base import (
    ActivityItem,
    ExamItem,
    Fact,
    GradeItem,
    SnapshotScope,
    SyncResult,
)
from backend.core.db import make_engine
from backend.core.diff import Differ, SuspiciousSnapshot
from backend.core.migrate import MigrationError, migrate
from backend.core.models import Change, ChatMessage, ChatThread, Deadline, Grade, StoredFact

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)

V1 = """
CREATE TABLE appstate (key VARCHAR NOT NULL PRIMARY KEY, value VARCHAR NOT NULL);
INSERT INTO appstate VALUES ('schema_version', '1'), ('last_visit_at', '2030-10-01T00:00:00+00:00');
CREATE TABLE course (id INTEGER PRIMARY KEY, source VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
  first_seen_at DATETIME NOT NULL, updated_at DATETIME NOT NULL, content_hash VARCHAR NOT NULL,
  name VARCHAR NOT NULL, short_name VARCHAR, lva_nrs JSON, term VARCHAR, url VARCHAR,
  course_type VARCHAR, ects FLOAT, moodle_course_id INTEGER, progress INTEGER, removed_at DATETIME);
CREATE TABLE deadline (id INTEGER PRIMARY KEY, source VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
  first_seen_at DATETIME NOT NULL, updated_at DATETIME NOT NULL, content_hash VARCHAR NOT NULL,
  title VARCHAR NOT NULL, module VARCHAR NOT NULL, due DATETIME NOT NULL, course_name VARCHAR,
  moodle_course_id INTEGER, lva_nrs JSON, term VARCHAR, url VARCHAR, moodle_open BOOLEAN,
  in_ical BOOLEAN NOT NULL, done BOOLEAN NOT NULL, hidden BOOLEAN NOT NULL, removed_at DATETIME);
INSERT INTO deadline VALUES (1, 'moodle', '5', '2030-10-01 00:00:00', '2030-10-01 00:00:00', 'h',
  'Mine', 'assign', '2030-10-20 00:00:00', NULL, NULL, '[]', NULL, NULL, 1, 1, 1, 0, NULL);
CREATE TABLE exam (id INTEGER PRIMARY KEY, title VARCHAR);
CREATE TABLE grade (id INTEGER PRIMARY KEY, title VARCHAR);
CREATE TABLE file (id INTEGER PRIMARY KEY);
"""


def v1(path: Path, extra: str = "") -> Path:
    with closing(sqlite3.connect(path)) as c:
        c.executescript(V1 + extra)
        c.commit()
    return path


def test_migration_keeps_local_flags_and_makes_a_backup(tmp_path: Path) -> None:
    db = v1(tmp_path / "jku-hub.sqlite3")
    engine = make_engine(db)
    with Session(engine) as s:
        row = s.exec(select(Deadline)).one()
        assert (row.title, row.done) == ("Mine", True)
        assert s.exec(select(Grade)).all() == []
    engine.dispose()
    (backup,) = tmp_path.glob("*.v1-*.bak.sqlite3")
    with closing(sqlite3.connect(backup)) as c:
        assert c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone() == (
            "1",
        )
        assert c.execute("SELECT done FROM deadline").fetchone() == (1,)
    assert migrate(db) == []  # second start: nothing to do, no second backup
    assert len(list(tmp_path.glob("*.bak.sqlite3"))) == 1


def test_migration_refuses_unexpected_data_and_changes_nothing(tmp_path: Path) -> None:
    db = v1(tmp_path / "jku-hub.sqlite3", "INSERT INTO grade VALUES (1, 'x');")
    with pytest.raises(MigrationError, match="grade"):
        migrate(db)
    with closing(sqlite3.connect(db)) as c:
        assert c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone() == (
            "1",
        )
        assert c.execute("SELECT count(*) FROM grade").fetchone() == (1,)
        assert c.execute("SELECT count(*) FROM exam").fetchone() == (
            0,
        )  # dropped, then rolled back


def test_newer_database_is_refused(tmp_path: Path) -> None:
    db = v1(tmp_path / "d.sqlite3", "UPDATE appstate SET value='99' WHERE key='schema_version';")
    with pytest.raises(MigrationError, match="newer"):
        migrate(db)


def test_v4_to_v5_adds_the_chat_tables_and_keeps_the_data(tmp_path: Path) -> None:
    db = tmp_path / "jku-hub.sqlite3"
    engine = make_engine(db)
    with Session(engine) as s:
        s.add(
            Deadline(
                source="moodle",
                source_id="5",
                first_seen_at=NOW,
                updated_at=NOW,
                content_hash="h",
                title="Mine",
                due=NOW,
                done=True,
            )
        )
        s.commit()
    engine.dispose()
    with closing(sqlite3.connect(db)) as c:  # make it look like a version 4 database
        c.execute("DROP TABLE chatmessage")
        c.execute("DROP TABLE chatthread")
        c.execute("UPDATE appstate SET value='4' WHERE key='schema_version'")
        c.commit()

    engine = make_engine(db)
    with Session(engine) as s:
        assert s.exec(select(Deadline)).one().done is True
        assert s.exec(select(ChatThread)).all() == []
        assert s.exec(select(ChatMessage)).all() == []
        thread = ChatThread(title="Week", created_at=NOW, updated_at=NOW)
        s.add(thread)
        s.flush()
        assert thread.id is not None
        s.add(
            ChatMessage(
                thread_id=thread.id,
                role="user",
                kind="question",
                content="[]",
                text="Hi",
                created_at=NOW,
            )
        )
        s.commit()
        s.delete(thread)  # the database removes the thread's messages with it
        s.commit()
        assert s.exec(select(ChatMessage)).all() == []
    engine.dispose()
    (backup,) = tmp_path.glob("*.v4-*.bak.sqlite3")
    with closing(sqlite3.connect(backup)) as c:
        assert c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone() == (
            "4",
        )
        assert c.execute("SELECT done FROM deadline").fetchone() == (1,)
    with closing(sqlite3.connect(db)) as c:
        assert c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone() == (
            "5",
        )
    assert migrate(db) == []  # second start: nothing to do, no second backup
    assert len(list(tmp_path.glob("*.bak.sqlite3"))) == 1


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "t.sqlite3")
    yield engine
    engine.dispose()


def sync(
    engine: Engine,
    items: list[Any],
    *scopes: SnapshotScope,
    baseline: bool = False,
    accept: bool = False,
    facts: list[Fact] | None = None,
) -> list[tuple[str, str, str]]:
    with Session(engine) as s:
        before = len(s.exec(select(Change)).all())
        result = SyncResult(items=list(items), snapshots=list(scopes), facts=facts or [])
        Differ(s, NOW, baseline=baseline, accept_removals=accept).apply(result)
        s.commit()
        rows = s.exec(select(Change)).all()[before:]
        return [(c.kind, c.item_type, c.title) for c in rows]


def grade(n: int, text: str = "gut", **kw: Any) -> GradeItem:
    values: dict[str, Any] = {
        "numeric": True,
        "positive": True,
        "gpa_relevant": True,
        "gpa_value": 2.0,
        "ects": 3.0,
        "graded_on": date(2030, 7, 1),
        "lva_nr": "123.456",
        "term": "2030S",
        **kw,
    }
    return GradeItem("myjku", f"g{n}", f"Course {n}", text, "2", **values)


GRADES = SnapshotScope("grade", "myjku")


def test_grades_new_changed_and_first_sync(engine: Engine) -> None:
    assert sync(engine, [grade(1)], GRADES, baseline=True) == []
    assert sync(engine, [grade(1), grade(2)], GRADES) == [("added", "grade", "Course 2")]
    assert sync(engine, [grade(1), grade(2)], GRADES) == []
    assert sync(engine, [grade(1, "sehr gut"), grade(2)], GRADES) == [
        ("updated", "grade", "Course 1")
    ]


def test_several_grades_vanishing_is_not_believed(engine: Engine) -> None:
    rows = [grade(n) for n in range(4)]
    sync(engine, rows, GRADES, baseline=True)
    with pytest.raises(SuspiciousSnapshot):
        sync(engine, rows[:2], GRADES)
    assert sync(engine, rows[:3], GRADES) == [("removed", "grade", "Course 3")]
    assert sync(engine, rows, GRADES) == [("restored", "grade", "Course 3")]


def exam(n: int, hours: float = 100, **kw: Any) -> ExamItem:
    start = NOW + timedelta(hours=hours)
    return ExamItem("myjku", f"e{n}", f"Exam {n}", start, start + timedelta(hours=2), **kw)


EXAMS = SnapshotScope("exam", "myjku")


def test_exam_changes(engine: Engine) -> None:
    sync(engine, [exam(1, location="HS 1")], EXAMS, baseline=True)
    assert sync(engine, [exam(1, 120, location="HS 2", registration_state="SIGNON")], EXAMS) == [
        ("moved", "exam", "Exam 1"),
        ("room_changed", "exam", "Exam 1"),
        ("updated", "exam", "Exam 1"),
    ]
    assert sync(engine, [], EXAMS) == [("removed", "exam", "Exam 1")]


def test_seat_counts_are_stored_but_are_not_news(engine: Engine) -> None:
    sync(engine, [exam(1, registrations=10)], EXAMS, baseline=True)
    assert sync(engine, [exam(1, registrations=11)], EXAMS) == []


def test_past_exams_leaving_the_list_are_not_cancelled(engine: Engine) -> None:
    sync(engine, [exam(1, -5)], EXAMS, baseline=True)
    assert sync(engine, [], EXAMS) == []


def activity(n: int, course: int = 7, module: str = "resource", **kw: Any) -> ActivityItem:
    return ActivityItem("moodle-content", str(n), course, f"File {n}", module, "S1", n, **kw)


def content(course: int = 7) -> SnapshotScope:
    return SnapshotScope("activity", "moodle-content", moodle_course_id=course)


def test_existing_content_of_a_course_is_not_news_but_later_files_are(engine: Engine) -> None:
    assert sync(engine, [activity(1), activity(2)], content()) == []
    assert sync(engine, [activity(1), activity(2), activity(3)], content()) == [
        ("added", "activity", "File 3")
    ]
    # a course that shows up later is a first sync of its own
    assert sync(engine, [activity(50, course=8)], content(8)) == []
    assert sync(engine, [activity(1), activity(3)], content()) == [
        ("removed", "activity", "File 2")
    ]


def test_snapshot_of_one_course_never_removes_content_of_another(engine: Engine) -> None:
    sync(engine, [activity(1), activity(50, course=8)], content(), content(8))
    assert sync(engine, [activity(1)], content()) == []


def test_renaming_and_labels_are_silent(engine: Engine) -> None:
    sync(engine, [activity(1)], content())
    renamed = replace(activity(1), name="Other", position=9)
    assert sync(engine, [renamed, activity(2, module="label")], content()) == []
    assert sync(engine, [renamed], content()) == []


def test_empty_course_stays_first_sync_only_once(engine: Engine) -> None:
    sync(engine, [], content())
    assert sync(engine, [activity(1)], content()) == [("added", "activity", "File 1")]


def test_facts_are_replaced(engine: Engine) -> None:
    sync(engine, [], facts=[Fact("k", {"a": 1})])
    sync(engine, [], facts=[Fact("k", {"a": 2})])
    with Session(engine) as s:
        assert s.exec(select(StoredFact)).one().value == {"a": 2}

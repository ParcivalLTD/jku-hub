"""SQLite schema. Datetimes are timezone-aware UTC (SQLModel >= 0.0.50 enforces it).

A schema change needs a new SCHEMA_VERSION and a step in ``backend.core.migrate``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

SCHEMA_VERSION = 5


def to_db(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("naive datetime: every item datetime must be timezone-aware")
    return value.astimezone(UTC)


def from_db(value: datetime) -> datetime:
    return value.astimezone(UTC)


class Tracked(SQLModel):
    source: str = Field(index=True)
    source_id: str = Field(index=True)
    first_seen_at: datetime
    updated_at: datetime
    content_hash: str


class Course(Tracked, table=True):
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: int | None = Field(default=None, primary_key=True)
    name: str
    short_name: str | None = None
    lva_nrs: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    term: str | None = None
    url: str | None = None
    course_type: str | None = None
    ects: float | None = None
    moodle_course_id: int | None = Field(default=None, index=True)
    progress: int | None = None
    removed_at: datetime | None = None
    lecturers: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    hours_per_week: float | None = None
    code: str | None = None


class CourseEvent(Tracked, table=True):
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: int | None = Field(default=None, primary_key=True)
    uid: str
    kind: str
    title: str
    start: datetime = Field(index=True)
    end: datetime
    lva_nr: str | None = Field(default=None, index=True)
    term: str | None = None
    lecturer: str | None = None
    course_type: str | None = None
    location: str | None = None
    description: str | None = None
    removed_at: datetime | None = None


class Deadline(Tracked, table=True):
    """One Moodle calendar event, merged from the AJAX timeline and the calendar export."""

    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: int | None = Field(default=None, primary_key=True)
    title: str
    module: str = "other"
    due: datetime = Field(index=True)  # meetings: the start
    ends_at: datetime | None = None  # meetings only
    course_name: str | None = None
    moodle_course_id: int | None = None
    lva_nrs: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    term: str | None = None
    url: str | None = None
    # True: in Moodle's timeline. False: was in it, no longer (submitted or closed).
    # None: never seen there (e.g. a plain calendar entry).
    moodle_open: bool | None = None
    in_ical: bool = False
    done: bool = False  # local
    hidden: bool = False  # local
    removed_at: datetime | None = None


class Change(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    kind: str  # added | removed | moved | room_changed | restored
    item_type: str  # event | deadline
    item_id: int = Field(index=True)
    title: str
    detected_at: datetime = Field(index=True)
    old: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    new: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))


class SyncRun(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    connector: str = Field(index=True)
    started_at: datetime
    finished_at: datetime | None = None
    status: str = "running"  # running | ok | degraded | auth_required | error
    items: int = 0
    added: int = 0
    changed: int = 0
    removed: int = 0
    error: str | None = None


class ConnectorState(SQLModel, table=True):
    name: str = Field(primary_key=True)
    health: str = "never_run"
    last_success_at: datetime | None = None
    last_error: str | None = None
    last_error_at: datetime | None = None
    consecutive_failures: int = 0


class AppState(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str


class UiSession(SQLModel, table=True):
    token_hash: str = Field(primary_key=True)
    expires_at: datetime


class Exam(Tracked, table=True):
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: int | None = Field(default=None, primary_key=True)
    title: str
    start: datetime = Field(index=True)
    end: datetime | None = None
    lva_nr: str | None = Field(default=None, index=True)
    term: str | None = None
    course_type: str | None = None
    location: str | None = None
    mode: str | None = None
    registration_state: str | None = None
    registration_begin: datetime | None = None
    registration_end: datetime | None = None
    unregister_deadline: datetime | None = None
    registrations: int | None = None
    max_registrations: int | None = None
    past: bool = False
    removed_at: datetime | None = None


class Grade(Tracked, table=True):
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: int | None = Field(default=None, primary_key=True)
    title: str
    grade: str
    grade_short: str | None = None
    numeric: bool
    positive: bool
    gpa_relevant: bool
    gpa_value: float | None = None
    ects: float
    graded_on: date
    course_type: str | None = None
    lva_nr: str | None = Field(default=None, index=True)
    term: str | None = None
    recognised: bool = False
    removed_at: datetime | None = None


class Activity(Tracked, table=True):
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: int | None = Field(default=None, primary_key=True)
    moodle_course_id: int = Field(index=True)
    name: str
    module: str
    section: str | None = None
    position: int = 0
    url: str | None = None
    removed_at: datetime | None = None


class StoredFact(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: Any = Field(default=None, sa_column=Column(JSON))
    updated_at: datetime


# --- milestone 3 ---------------------------------------------------------------------------------


class PlanItem(SQLModel, table=True):
    """Local study plan. Nothing is ever sent to JKU."""

    __table_args__ = (UniqueConstraint("course_type", "title"),)
    id: int | None = Field(default=None, primary_key=True)
    title: str
    course_type: str | None = None
    term: str


class CoursePage(SQLModel, table=True):
    """Stored public Studienhandbuch page."""

    page_id: int = Field(primary_key=True)
    value: Any = Field(default=None, sa_column=Column(JSON))
    fetched_at: datetime


class StudySession(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    course_key: str | None = Field(default=None, index=True)
    note: str | None = None
    started_at: datetime = Field(index=True)
    ended_at: datetime | None = None


class Notification(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    kind: str
    title: str
    body: str = ""
    created_at: datetime
    sent_at: datetime | None = None


class DownloadedFile(SQLModel, table=True):
    """A Moodle file saved on this computer by a download the owner confirmed (backend/files)."""

    __table_args__ = (UniqueConstraint("cmid", "remote_path"),)
    id: int | None = Field(default=None, primary_key=True)
    moodle_course_id: int = Field(index=True)
    cmid: int = Field(index=True)  # the resource or folder in Moodle
    activity: str  # its Moodle name
    remote_path: str  # "" for a resource's file; the path inside a folder
    local_path: str  # relative to JKU_HUB_FILES_DIR, "/"-separated
    size: int
    sha256: str
    downloaded_at: datetime


class ChatThread(SQLModel, table=True):
    """A conversation with the chat assistant (docs/api.md). Deleting it deletes its messages."""

    id: int | None = Field(default=None, primary_key=True)
    title: str
    created_at: datetime
    updated_at: datetime = Field(index=True)


class ChatMessage(SQLModel, table=True):
    """One turn of a chat thread, kept exactly as sent to or returned by the API."""

    id: int | None = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="chatthread.id", ondelete="CASCADE", index=True)
    role: str  # "user" | "assistant"
    kind: str  # "question" | "answer" | "tool_results"
    content: str  # JSON: the API content blocks exactly as returned (block.to_dict()) or sent
    text: str  # shown in the UI: the question or the joined answer text; "" for tool_results
    tools: str = "[]"  # JSON list of tool labels
    notice: str | None = None
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    created_at: datetime = Field(index=True)


class ChatUsage(SQLModel, table=True):
    """Tokens and answers per calendar month (Europe/Vienna), kept when threads are deleted."""

    month: str = Field(primary_key=True)  # "YYYY-MM" in Europe/Vienna
    answers: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

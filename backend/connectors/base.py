"""Connector contract shared by all data sources.

A connector turns one JKU source into *normalized items*. It never touches the database: the
sync runner persists items, computes diffs and maintains health (``ConnectorState``).

Brief interface → implementation:

* ``name``                      → ``Connector.name``
* ``health()``                  → ``ConnectorState.health`` (kept by the runner, see ``Health``)
* ``login()``                   → shared: one IdP session serves every system, so connectors that
                                  need a session declare ``needs_session`` and the runner calls the
                                  auth engine once for all of them
* ``sync(since)``               → ``Connector.sync(ctx)`` with ``ctx.since``
* ``last_success_at/last_error`` → ``ConnectorState`` columns

All datetimes in items are timezone-aware (UTC or Europe/Vienna); the runner stores UTC.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Literal, Protocol

if TYPE_CHECKING:
    from backend.core.http import PoliteClient


class Health(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"  # last run partly failed, or data is stale
    AUTH_REQUIRED = "auth_required"  # session expired and automatic re-login is not possible
    BROKEN = "broken"  # parser/format error: JKU changed something
    NEVER_RUN = "never_run"


# --- errors a connector may raise ---------------------------------------------------------


class ConnectorError(Exception):
    """Base class. The message is shown in the UI, so it must be clear and contain no secrets."""


class AuthRequired(ConnectorError):
    """The session is missing or expired (e.g. redirect to the IdP)."""


class SetupNeeded(ConnectorError):
    """The owner has to do something once; logging in again would not help."""


class SourceChanged(ConnectorError):
    """The response no longer has the expected structure (parser could not understand it)."""


class Unavailable(ConnectorError):
    """Network error, 5xx, maintenance window: temporary."""


# --- normalized items ----------------------------------------------------------------------

EventKind = Literal["course", "exam", "other"]


@dataclass(frozen=True, slots=True)
class RoomInfo:
    raw: str  # LOCATION as given, e.g. "HS 18", "K 034D", "S2 053", "MT 226/1"
    code: str | None  # normalized room code, e.g. "K 034D"; None if not recognised
    building_prefix: str | None  # e.g. "K", "S2", "MT"
    building_name: str | None  # e.g. "Keplergebäude"
    map_url: str | None  # building page or PDF plan
    alias: str | None = None  # e.g. "HS 18" when code was resolved from a Hörsaal alias


@dataclass(frozen=True, slots=True)
class EventItem:
    """One occurrence of a course date or exam."""

    source: str  # e.g. "kusss-ical"
    source_id: str  # stable per occurrence (see kusss.ical for the key scheme)
    uid: str  # iCalendar UID (several occurrences may share one)
    kind: EventKind
    title: str
    start: datetime
    end: datetime
    lva_nr: str | None = None  # "353.020"
    term: str | None = None  # "2026W"
    lecturer: str | None = None
    course_type: str | None = None  # VO, UE, KV, PR, VL, SE, …
    location: str | None = None
    room: RoomInfo | None = None
    description: str | None = None


# "meeting" (Zoom) entries sit in Moodle's timeline but are not deadlines; the API hides them.
DeadlineModule = Literal[
    "assign", "quiz", "checkmark", "lesson", "workshop", "forum", "meeting", "other"
]


@dataclass(frozen=True, slots=True)
class DeadlineItem:
    source: str  # "moodle-ajax" or "moodle-ical"
    source_id: str  # Moodle event id
    title: str
    due: datetime
    module: DeadlineModule = "other"
    course_name: str | None = None
    moodle_course_id: int | None = None
    lva_nrs: tuple[str, ...] = ()
    term: str | None = None
    url: str | None = None
    actionable: bool | None = None  # Moodle: action still possible (e.g. not yet submitted)
    overdue: bool | None = None
    end: datetime | None = None  # meetings only


@dataclass(frozen=True, slots=True)
class CourseItem:
    source: str  # "moodle-ajax", later "myjku"
    source_id: str
    name: str
    short_name: str | None = None
    lva_nrs: tuple[str, ...] = ()
    term: str | None = None
    url: str | None = None
    course_type: str | None = None
    ects: float | None = None
    moodle_course_id: int | None = None
    progress: int | None = None
    lecturers: tuple[str, ...] = ()
    hours_per_week: float | None = None
    code: str | None = None  # curriculum code, e.g. "123ABCDEF12"


@dataclass(frozen=True, slots=True)
class GradeItem:
    """One certificate (graded course). ``ects`` and the flags come from the university."""

    source: str  # "myjku"
    source_id: str  # myJKU uniqueId
    title: str
    grade: str  # text as given, e.g. "gut"
    grade_short: str | None
    numeric: bool
    positive: bool
    gpa_relevant: bool
    gpa_value: float | None
    ects: float
    graded_on: date
    course_type: str | None = None
    lva_nr: str | None = None  # None for recognised (external) courses
    term: str | None = None
    recognised: bool = False


@dataclass(frozen=True, slots=True)
class ExamItem:
    source: str  # "myjku"
    source_id: str  # examId
    title: str
    start: datetime
    end: datetime | None
    lva_nr: str | None = None
    term: str | None = None
    course_type: str | None = None
    location: str | None = None
    mode: str | None = None  # e.g. "WRITTEN"
    registration_state: str | None = None  # raw, e.g. "SIGNON"; meaning not confirmed
    registration_begin: datetime | None = None
    registration_end: datetime | None = None
    unregister_deadline: datetime | None = None
    registrations: int | None = None
    max_registrations: int | None = None
    past: bool = False


@dataclass(frozen=True, slots=True)
class ActivityItem:
    """One activity in a Moodle course (file, link, assignment, quiz, forum, ...)."""

    source: str  # "moodle-content"
    source_id: str  # course module id
    moodle_course_id: int
    name: str
    module: str  # "resource", "url", "assign", "quiz", "forum", ...
    section: str | None
    position: int  # display order inside the course
    url: str | None = None


@dataclass(frozen=True, slots=True)
class Fact:
    """A whole small document stored as JSON (current term, studies, StEOP, term dates, ...)."""

    key: str  # e.g. "myjku:term"
    value: Any  # JSON-serialisable


NormalizedItem = EventItem | DeadlineItem | CourseItem | GradeItem | ExamItem | ActivityItem
ItemKind = Literal["event", "deadline", "course", "grade", "exam", "activity"]


@dataclass(frozen=True, slots=True)
class SnapshotScope:
    """Declares that a result is *complete* for this kind (and time window) from this source.

    Items of that source/kind that exist in the DB, fall into the window and are absent from the
    result are marked removed (e.g. a cancelled class). Without a scope nothing is ever removed.
    """

    kind: ItemKind
    source: str
    window_start: datetime | None = None
    window_end: datetime | None = None
    # activities: the snapshot covers this Moodle course only
    moodle_course_id: int | None = None
    # courses: the snapshot covers this term only
    term: str | None = None


@dataclass(slots=True)
class SyncResult:
    items: list[NormalizedItem] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    snapshots: list[SnapshotScope] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)  # non-fatal problems → health "degraded"


@dataclass(slots=True)
class SyncContext:
    http: PoliteClient
    now: datetime
    since: datetime | None = None  # last successful sync of this connector
    facts: Mapping[str, Any] = field(default_factory=dict)  # stored facts of all connectors


class Connector(Protocol):
    name: str  # stable id, e.g. "kusss-ical"
    label: str  # UI label, e.g. "KUSSS timetable (iCal)"
    needs_session: bool  # True → runner ensures a logged-in session first
    interval_s: int  # base sync interval (jitter is added by the scheduler)

    def sync(self, ctx: SyncContext) -> SyncResult: ...

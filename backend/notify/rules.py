"""Which push messages are due: exactly the rules and keys of docs/notifications.md.

Pure: the caller passes database rows (``Snapshot``) and ``now``; nothing is read, stored or sent
here, and whether a key was already sent is the service's business.

Keys (a key is sent at most once):

=============================================  ==================================================
``change:<change id>``                         grade / event / exam / deadline / activity changes
``due48:<deadline id>:<due>``                  open deadline due in (6 h, 48 h]
``due6:<deadline id>:<due>``                   open deadline due in (0, 6 h]
``regopen:<exam id>:<registration begin>``     begin <= now < end
``regclose:<exam id>:<registration end>``      now < end <= now + 24 h
``unreg:<exam id>:<unregister deadline>``      registered exam, now < deadline <= now + 24 h
``term:<term>:mainRegistration:<start|end>``   period starts today / ends tomorrow (Vienna date)
``auth:<connector>:<last_error_at>``           connector in ``auth_required``
=============================================  ==================================================

Datetimes inside keys are UTC ISO 8601 (``2030-10-07T08:00:00+00:00``, as in ``Change.old``):
a deadline that moves gets fresh reminder keys.

"A connector *becomes* auth_required": ``last_error_at`` changes on every failed sync, so the
auth rule also needs ``Snapshot.auth_sent`` and stays quiet while an ``auth:<connector>:*``
message newer than the connector's last success exists (one message per expiry, not per sync).

Privacy: with ``details=False`` titles and bodies are fixed texts (the term id, e.g. "2030W", is
the only variable part): never a course or item title, grade, room, person, LVA number or connector
name. Login messages never carry details. Times are shown in Europe/Vienna.

Priorities: grades and cancellations (classes and exams removed) ``high``; time-based reminders
(due48, due6, regopen, regclose, unreg, term) and the login reminder ``default``; all other
changes ``low``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from backend.api.serialize import VIENNA
from backend.connectors.base import Health
from backend.core.diff import MEETING
from backend.core.models import (
    Change,
    ConnectorState,
    CourseEvent,
    Deadline,
    Exam,
    from_db,
    to_db,
)

Priority = Literal["high", "default", "low"]
PRIORITIES: tuple[Priority, ...] = ("high", "default", "low")

DUE_SOON = timedelta(hours=48)
DUE_VERY_SOON = timedelta(hours=6)
CLOSES_SOON = timedelta(hours=24)
REGISTERED = "SIGNON"  # the only registration state seen for "registered" (see api/m2.exam_json)
MAIN_REGISTRATION = "mainRegistration"
DASH = "\N{EN DASH}"
_TERM = re.compile(r"\d{4}[WS]")
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True, slots=True)
class Message:
    key: str
    title: str
    body: str
    priority: Priority
    tags: tuple[str, ...] = ()
    click: str | None = None  # Moodle link (deadlines only)


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The rows the rules look at. Extra rows are harmless: every rule filters for itself."""

    changes: Sequence[Change] = ()
    deadlines: Sequence[Deadline] = ()  # reminders, and the links of deadline changes
    exams: Sequence[Exam] = ()  # reminders, and the dates of exam room changes
    events: Sequence[CourseEvent] = ()  # the dates of class room changes
    connectors: Sequence[ConnectorState] = ()
    terms: Any = None  # value of StoredFact "myjku:terms"
    # connector name -> created_at of its newest ``auth:<connector>:*`` Notification row
    auth_sent: Mapping[str, datetime] = field(default_factory=dict)


# Texts without details: what kind of thing happened, nothing that names a course.
_OFF = {
    "grade": "A new grade is in. Open JKU Hub to see it.",
    "event_removed": "A class on your timetable was cancelled or removed.",
    "event_moved": "A class on your timetable has a new time.",
    "event_room": "A class on your timetable has a new room.",
    "exam_added": "A new exam date is listed.",
    "exam_moved": "An exam has a new time.",
    "exam_room": "An exam has a new room.",
    "exam_removed": "An exam date was cancelled or removed.",
    "deadline": "A new deadline was added in Moodle.",
    "activity": "New material was added to one of your Moodle courses.",
    "due48": "A Moodle deadline is due within 48 hours.",
    "due6": "A Moodle deadline is due within 6 hours.",
    "regopen": "Registration for one of your exams is open.",
    "regclose": "Registration for one of your exams closes within 24 hours.",
    "unreg": "The time to unregister from one of your exams ends within 24 hours.",
}
AUTH_BODY = "A JKU source needs a fresh login. Open JKU Hub and log in again."


def due_messages(snapshot: Snapshot, now: datetime, *, details: bool) -> list[Message]:
    """Every message whose trigger holds at ``now`` (aware), one per key, in a stable order."""
    rules = _Rules(snapshot, to_db(now), details)
    found: dict[str, Message] = {}
    for message in rules.all():
        found.setdefault(message.key, message)
    return list(found.values())


def day_time(value: datetime) -> str:
    """``Tue 7 Oct, 10:15`` in Vienna time (locale-independent)."""
    local = from_db(value).astimezone(VIENNA)
    return f"{_DAYS[local.weekday()]} {local.day} {_MONTHS[local.month - 1]}, {local:%H:%M}"


def stamp(value: datetime) -> str:
    """A datetime as it appears in keys: UTC ISO 8601."""
    return from_db(value).isoformat()


class _Rules:
    def __init__(self, snapshot: Snapshot, now: datetime, details: bool) -> None:
        self.s = snapshot
        self.now = now
        self.details = details
        self.deadline_by_id = {d.id: d for d in snapshot.deadlines if d.id is not None}
        self.exam_by_id = {x.id: x for x in snapshot.exams if x.id is not None}
        self.event_by_id = {e.id: e for e in snapshot.events if e.id is not None}

    def all(self) -> Iterator[Message]:
        for change in sorted(self.s.changes, key=lambda c: c.id or 0):
            message = self.change(change)
            if message is not None:
                yield message
        yield from self.deadlines()
        yield from self.exams()
        yield from self.terms()
        yield from self.auth()

    def text(self, kind: str, *parts: str | None) -> str:
        """The details-off text, or the given details joined with ", "."""
        if not self.details:
            return _OFF[kind]
        return ", ".join(p for p in parts if p) or _OFF[kind]

    # -- changes ----------------------------------------------------------------------------

    def change(self, c: Change) -> Message | None:
        if c.id is None:
            return None
        key = f"change:{c.id}"
        if c.item_type == "grade" and c.kind in ("added", "updated"):
            grade = _value(c.new, "grade")
            body = self.text("grade", f"{c.title} {DASH} {grade}" if grade else c.title)
            return Message(key, "New grade", body, "high", ("mortar_board",))
        if c.item_type == "event":
            return self.event_change(key, c)
        if c.item_type == "exam":
            return self.exam_change(key, c)
        if c.item_type == "deadline" and c.kind == "added":
            due = _when(c.new, "due")
            deadline = self.deadline_by_id.get(c.item_id)
            body = self.text("deadline", c.title, f"due {day_time(due)}" if due else None)
            click = _link(deadline.url) if deadline else None
            return Message(key, "New deadline", body, "low", ("pencil",), click)
        if c.item_type == "activity" and c.kind == "added":
            body = self.text("activity", c.title)
            return Message(key, "New material in Moodle", body, "low", ("books",))
        return None

    def event_change(self, key: str, c: Change) -> Message | None:
        if c.kind == "removed":
            start = _when(c.old, "start")
            if start is None or start <= self.now:
                return None
            body = self.text("event_removed", c.title, day_time(start))
            return Message(key, "Class cancelled or removed", body, "high", ("x",))
        if c.kind == "moved":
            body = self.text("event_moved", c.title, *_moved(c))
            return Message(key, "Class moved", body, "low", ("calendar",))
        if c.kind == "room_changed":
            event = self.event_by_id.get(c.item_id)
            when = day_time(event.start) if event else None
            body = self.text("event_room", c.title, _room(c), when)
            return Message(key, "Room changed", body, "low", ("round_pushpin",))
        return None

    def exam_change(self, key: str, c: Change) -> Message | None:
        if c.kind == "added":
            start = _when(c.new, "start")
            body = self.text(
                "exam_added", c.title, day_time(start) if start else None, _value(c.new, "location")
            )
            return Message(key, "New exam date", body, "low", ("memo",))
        if c.kind == "moved":
            body = self.text("exam_moved", c.title, *_moved(c))
            return Message(key, "Exam moved", body, "low", ("memo",))
        if c.kind == "room_changed":
            exam = self.exam_by_id.get(c.item_id)
            when = day_time(exam.start) if exam else None
            body = self.text("exam_room", c.title, _room(c), when)
            return Message(key, "Exam room changed", body, "low", ("memo",))
        if c.kind == "removed":
            start = _when(c.old, "start")
            body = self.text("exam_removed", c.title, day_time(start) if start else None)
            return Message(key, "Exam cancelled or removed", body, "high", ("x",))
        return None

    # -- reminders --------------------------------------------------------------------------

    def deadlines(self) -> Iterator[Message]:
        for d in sorted(self.s.deadlines, key=lambda d: (d.due, d.id or 0)):
            if d.id is None or not _open(d):
                continue
            due = from_db(d.due)
            left = due - self.now
            if timedelta(0) < left <= DUE_VERY_SOON:
                key, title, kind = f"due6:{d.id}:{stamp(due)}", "Deadline in 6 hours", "due6"
            elif DUE_VERY_SOON < left <= DUE_SOON:
                key, title, kind = f"due48:{d.id}:{stamp(due)}", "Deadline in 2 days", "due48"
            else:
                continue
            body = self.text(kind, d.title, f"due {day_time(due)}")
            tags = ("alarm_clock",) if kind == "due6" else ("hourglass",)
            yield Message(key, title, body, "default", tags, _link(d.url))

    def exams(self) -> Iterator[Message]:
        for x in sorted(self.s.exams, key=lambda x: (x.start, x.id or 0)):
            if x.id is None or x.removed_at is not None:
                continue
            begin = from_db(x.registration_begin) if x.registration_begin else None
            end = from_db(x.registration_end) if x.registration_end else None
            unreg = from_db(x.unregister_deadline) if x.unregister_deadline else None
            exam_on = f"exam {day_time(x.start)}"
            if begin is not None and end is not None and begin <= self.now < end:
                body = self.text("regopen", x.title, exam_on, f"register until {day_time(end)}")
                key = f"regopen:{x.id}:{stamp(begin)}"
                yield Message(key, "Exam registration open", body, "default", ("memo",))
            if (
                end is not None
                and (begin is None or begin <= self.now)
                and self.now < end <= self.now + CLOSES_SOON
            ):
                body = self.text("regclose", x.title, exam_on, f"closes {day_time(end)}")
                key = f"regclose:{x.id}:{stamp(end)}"
                yield Message(key, "Exam registration closes soon", body, "default", ("memo",))
            if (
                x.registration_state == REGISTERED
                and unreg is not None
                and self.now < unreg <= self.now + CLOSES_SOON
            ):
                body = self.text("unreg", x.title, exam_on, f"unregister by {day_time(unreg)}")
                key = f"unreg:{x.id}:{stamp(unreg)}"
                title = "Last day to unregister from an exam"
                yield Message(key, title, body, "default", ("memo",))

    def terms(self) -> Iterator[Message]:
        today = self.now.astimezone(VIENNA).date()
        for term, start, end in _main_registrations(self.s.terms):
            if start == today:
                yield Message(
                    f"term:{term}:{MAIN_REGISTRATION}:start",
                    "Course registration opens today",
                    f"KUSSS course registration for {term} opens today.",
                    "default",
                    ("clipboard",),
                )
            if end == today + timedelta(days=1):
                yield Message(
                    f"term:{term}:{MAIN_REGISTRATION}:end",
                    "Course registration ends tomorrow",
                    f"KUSSS course registration for {term} ends tomorrow.",
                    "default",
                    ("clipboard",),
                )

    def auth(self) -> Iterator[Message]:
        for state in sorted(self.s.connectors, key=lambda c: c.name):
            if state.health != Health.AUTH_REQUIRED.value:
                continue
            sent = self.s.auth_sent.get(state.name)
            success = state.last_success_at
            if sent is not None and (success is None or from_db(sent) >= from_db(success)):
                continue  # already told about this expiry
            since = stamp(state.last_error_at) if state.last_error_at else "unknown"
            key = f"auth:{state.name}:{since}"
            yield Message(key, "JKU login needed", AUTH_BODY, "default", ("key",))


# -- helpers ----------------------------------------------------------------------------------


def _open(d: Deadline) -> bool:
    return (
        not d.done
        and not d.hidden
        and d.removed_at is None
        and d.module != MEETING
        and d.moodle_open is not False
    )


def _value(values: Mapping[str, Any] | None, name: str) -> str | None:
    value = (values or {}).get(name)
    return str(value) if value not in (None, "") else None


def _when(values: Mapping[str, Any] | None, name: str) -> datetime | None:
    raw = (values or {}).get(name)
    if not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _moved(c: Change) -> tuple[str | None, str | None]:
    new, old = _when(c.new, "start"), _when(c.old, "start")
    return (
        f"now {day_time(new)}" if new else None,
        f"was {day_time(old)}" if old else None,
    )


def _room(c: Change) -> str:
    location = _value(c.new, "location")
    return f"now in {location}" if location else "no room given any more"


def _link(url: str | None) -> str | None:
    """Only plain https links go into the Click header."""
    if not url or not url.startswith("https://") or len(url) > 2000:
        return None
    if not url.isascii() or not url.isprintable() or any(ch.isspace() for ch in url):
        return None
    return url


def _main_registrations(terms: Any) -> Iterator[tuple[str, date | None, date | None]]:
    """(term, start, end) of every ``mainRegistration`` period in StoredFact "myjku:terms"."""
    if not isinstance(terms, list):
        return
    for term in terms:
        if not isinstance(term, Mapping):
            continue
        name, periods = term.get("term"), term.get("periods")
        if not isinstance(name, str) or not _TERM.fullmatch(name) or not isinstance(periods, list):
            continue
        for period in periods:
            if isinstance(period, Mapping) and period.get("kind") == MAIN_REGISTRATION:
                yield name, _date(period.get("start")), _date(period.get("end"))


def _date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None

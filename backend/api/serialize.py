"""JSON views of database rows (contract: docs/api.md)."""

from __future__ import annotations

import re
from collections.abc import Collection
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import Session, col, select

from backend.core.models import (
    Change,
    Course,
    CourseEvent,
    Deadline,
    Exam,
    Grade,
    from_db,
    to_db,
)
from backend.core.rooms import parse_room

VIENNA = ZoneInfo("Europe/Vienna")
RECENT_CHANGE = timedelta(days=7)
COURSE_KEY = re.compile(r"\d{4}[WS]-[0-9A-Z]{3}\.[0-9A-Z]{3}")


def course_key(term: str | None, lva_nr: str | None) -> str | None:
    key = f"{term}-{lva_nr}"
    return key if term and lva_nr and COURSE_KEY.fullmatch(key) else None


def iso(value: datetime | None) -> str | None:
    return from_db(value).astimezone(VIENNA).isoformat() if value else None


def change_json(c: Change) -> dict[str, Any]:
    def local(values: dict[str, Any] | None) -> dict[str, Any] | None:
        if values is None:
            return None
        return {
            k: datetime.fromisoformat(v).astimezone(VIENNA).isoformat()
            if k in ("start", "end", "due") and v
            else v
            for k, v in values.items()
        }

    return {
        "id": c.id,
        "kind": c.kind,
        "item_type": c.item_type,
        "item_id": c.item_id,
        "title": c.title,
        "detected_at": iso(c.detected_at),
        "old": local(c.old),
        "new": local(c.new),
    }


_STATUS = {"moved": "moved", "room_changed": "room_changed", "added": "new", "restored": "new"}


def room_json(location: str | None) -> dict[str, Any] | None:
    room = parse_room(location)
    if room is None:
        return None
    return {
        "raw": room.raw,
        "code": room.code,
        "building_prefix": room.building_prefix,
        "building_name": room.building_name,
        "map_url": room.map_url,
        "alias": room.alias,
    }


def meeting_json(d: Deadline, known: Collection[str] | None = None) -> dict[str, Any]:
    """A Zoom meeting from Moodle's timeline, shown in the timetable (negative id: not a class)."""
    return {
        "id": -(d.id or 0),
        "kind": "other",
        "title": d.title,
        "lva_nr": d.lva_nrs[0] if d.lva_nrs else None,
        "course_type": None,
        "lecturer": None,
        "start": iso(d.due),
        "end": iso(d.ends_at or d.due),
        "location": "Zoom",
        "room": None,
        "status": "scheduled",
        "change": None,
        "source": d.source,
        "course_key": own_key(d, known),
    }


def deadline_keys(d: Deadline) -> list[str]:
    keys = (course_key(d.term, nr) for nr in d.lva_nrs or [])
    return [k for k in keys if k]


def own_key(d: Deadline, known: Collection[str] | None) -> str | None:
    """Moodle courses cover whole groups of LVA numbers: link only to the owner's own one."""
    return next((k for k in deadline_keys(d) if known is None or k in known), None)


def known_keys(s: Session) -> set[str]:
    """Courses that have a page: from myJKU, the timetable, grades or exams."""
    keys = {
        course_key(c.term, nr)
        for c in s.exec(
            select(Course).where(Course.source == "myjku", col(Course.removed_at).is_(None))
        ).all()
        for nr in c.lva_nrs or []
    }
    for model in (CourseEvent, Grade, Exam):
        rows = s.exec(select(model.term, model.lva_nr).distinct()).all()
        keys |= {course_key(term, nr) for term, nr in rows}
    return {k for k in keys if k}


def event_json(e: CourseEvent, change: Change | None) -> dict[str, Any]:
    status = "scheduled"
    if e.removed_at is not None:
        status = "cancelled"
    elif change is not None:
        status = _STATUS.get(change.kind, "scheduled")
    return {
        "id": e.id,
        "kind": e.kind,
        "title": e.title,
        "lva_nr": e.lva_nr,
        "course_type": e.course_type,
        "lecturer": e.lecturer,
        "start": iso(e.start),
        "end": iso(e.end),
        "location": e.location,
        "room": room_json(e.location),
        "status": status,
        "change": change_json(change) if change else None,
        "source": e.source,
        "course_key": course_key(e.term, e.lva_nr),
    }


def deadline_json(
    d: Deadline, now: datetime, known: Collection[str] | None = None
) -> dict[str, Any]:
    return {
        "id": d.id,
        "title": d.title,
        "module": d.module,
        "course_name": d.course_name,
        "lva_nrs": d.lva_nrs or [],
        "due": iso(d.due),
        "url": d.url,
        "done": d.done,
        "hidden": d.hidden,
        "overdue": d.due < to_db(now) and d.moodle_open is True and not d.done,
        "moodle_open": d.moodle_open,
        "first_seen_at": iso(d.first_seen_at),
        "source": d.source,
        "course_key": own_key(d, known),
    }


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, VIENNA)

"""The merged calendar feed: one iCalendar file for calendar apps (docs/api.md, part 2).

Pure: database rows in, bytes out. All times are written in UTC, so no VTIMEZONE is needed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event

from backend.core.models import CourseEvent, Deadline, Exam, from_db

PAST = timedelta(days=30)  # how far back the feed reaches
CANCELLED_FOR = timedelta(days=7)  # removed items stay visible as cancelled this long
REGISTRATION_KINDS = {"mainRegistration": "LVA-Anmeldung"}
VIENNA = ZoneInfo("Europe/Vienna")
REGISTERED = "SIGNON"  # the only registration state seen so far that means "registered"


def build_feed(
    events: Iterable[CourseEvent],
    exams: Iterable[Exam],
    deadlines: Iterable[Deadline],
    terms: Sequence[dict[str, Any]] | None,
    now: datetime,
) -> bytes:
    """Rows may be unfiltered: the rules for what goes in live here."""
    now = from_db(now)
    since = now - PAST
    cal = Calendar()
    cal.add("prodid", "-//JKU Hub//calendar feed//EN")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("method", "PUBLISH")
    cal.add("x-wr-calname", "JKU Hub")
    cal.add("x-published-ttl", "PT1H")
    cal.add("refresh-interval", timedelta(hours=1), parameters={"VALUE": "DURATION"})

    for e in events:
        state = _state(e.removed_at, now)
        if state is None or from_db(e.end) < since:
            continue
        title = f"{e.title} ({e.course_type})" if e.course_type else e.title
        details = [f"LVA {e.lva_nr}" if e.lva_nr else None, e.lecturer, e.term]
        cal.add_component(
            _event(
                uid=_uid("class", e.source, e.source_id),
                summary=title,
                start=from_db(e.start),
                end=from_db(e.end),
                now=now,
                modified=e.updated_at,
                cancelled=state == "cancelled",
                category="Class",
                location=e.location,
                description=" · ".join(x for x in details if x),
            )
        )

    for x in exams:
        state = _state(x.removed_at, now)
        if state is None or x.registration_state != REGISTERED:
            continue
        start = from_db(x.start)
        end = from_db(x.end) if x.end else start
        if end < since:
            continue
        title = f"{x.title} ({x.course_type})" if x.course_type else x.title
        cal.add_component(
            _event(
                uid=_uid("exam", x.source, x.source_id),
                summary=f"Exam: {title}",
                start=start,
                end=end,
                now=now,
                modified=x.updated_at,
                cancelled=state == "cancelled",
                category="Exam",
                location=x.location,
                description=f"LVA {x.lva_nr}" if x.lva_nr else None,
            )
        )

    for d in deadlines:
        due = from_db(d.due)
        if d.removed_at is not None or due < since:
            continue
        if d.module == "meeting":
            if d.moodle_open is not True:
                continue
            end, category = (from_db(d.ends_at) if d.ends_at else due), "Meeting"
        else:
            if d.done or d.hidden or d.moodle_open is False:
                continue
            end, category = due, "Deadline"
        cal.add_component(
            _event(
                uid=_uid(category.lower(), d.source, d.source_id),
                summary=d.title,
                start=due,
                end=end,
                now=now,
                modified=d.updated_at,
                cancelled=False,
                category=category,
                description=d.course_name,
                url=d.url if d.url and d.url.startswith("https://") else None,
            )
        )

    today = now.astimezone(VIENNA).date()
    for dates in terms or []:
        for p in dates.get("periods", []):
            label = REGISTRATION_KINDS.get(p.get("kind", ""))
            if label is None:
                continue
            first, last = date.fromisoformat(p["start"]), date.fromisoformat(p["end"])
            if last < today - PAST:
                continue
            ev = Event()
            ev.add("uid", f"term-{dates['term']}-{p['kind']}@jku-hub")
            ev.add("summary", f"{label} {dates['term']}")
            ev.add("dtstart", first)
            ev.add("dtend", last + timedelta(days=1))  # DTEND of an all-day event is exclusive
            ev.add("dtstamp", now)
            ev.add("transp", "TRANSPARENT")
            ev.add("categories", ["Registration"])
            cal.add_component(ev)

    return bytes(cal.to_ical())


def _state(removed_at: datetime | None, now: datetime) -> str | None:
    """ "live", "cancelled" (removed recently) or None (removed long ago: left out)."""
    if removed_at is None:
        return "live"
    return "cancelled" if from_db(removed_at) >= now - CANCELLED_FOR else None


def _uid(kind: str, source: str, source_id: str) -> str:
    # stable across rebuilds of the database, and it does not repeat the source's own ids
    digest = hashlib.sha256(f"{source}\x00{source_id}".encode()).hexdigest()[:32]
    return f"{kind}-{digest}@jku-hub"


def _event(
    *,
    uid: str,
    summary: str,
    start: datetime,
    end: datetime,
    now: datetime,
    modified: datetime,
    cancelled: bool,
    category: str,
    location: str | None = None,
    description: str | None = None,
    url: str | None = None,
) -> Event:
    ev = Event()
    ev.add("uid", uid)
    ev.add("summary", f"Cancelled: {summary}" if cancelled else summary)
    ev.add("dtstart", start)
    ev.add("dtend", max(start, end))
    ev.add("dtstamp", now)
    ev.add("last-modified", from_db(modified))
    ev.add("categories", [category])
    ev.add("status", "CANCELLED" if cancelled else "CONFIRMED")
    if category in ("Deadline",):
        ev.add("transp", "TRANSPARENT")  # a deadline does not make you busy
    if location:
        ev.add("location", location)
    if description:
        ev.add("description", description)
    if url:
        ev.add("url", url)
    return ev

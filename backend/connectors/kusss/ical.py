"""Parser for the KUSSS calendar feed (K1, docs/endpoints.md section 3.1).

Key scheme: every VEVENT is exactly one occurrence with its own stable UID, so ``source_id`` is
the UID. The rest of JKU Hub (diffing, "moved", "removed") relies on that. If KUSSS ever sends
recurrences or repeats a UID, parsing fails loudly with ``SourceChanged`` instead of losing or
merging dates.

The feed has no STATUS today. Should ``STATUS:CANCELLED`` appear, the event is left out, so the
snapshot diff reports it as removed, exactly like an event that vanished from the feed.

All datetimes are returned in UTC, which keeps comparisons and durations right across DST.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from icalendar import Calendar

from backend.connectors.base import EventItem, EventKind, SourceChanged
from backend.core.rooms import parse_room

VIENNA = ZoneInfo("Europe/Vienna")
NO_TITLE = "(no title)"

_UID_KINDS: tuple[tuple[str, EventKind], ...] = (
    ("at-jku-kusss-coursedate-", "course"),
    ("at-jku-kusss-exam-", "exam"),
)
_EXAM_TAG = "LVA-Prüfung"
_RECURRENCE_PROPERTIES = ("RRULE", "RDATE", "EXRULE", "EXDATE", "RECURRENCE-ID")

# " / " separates parts. The lookahead leaves the second space in place, so an empty part
# ("Title / / (…)") is still seen as a part.
_SEPARATOR_RE = re.compile(r" /(?= )")
_COURSE_REF_RE = re.compile(r"\(([0-9]{3})([0-9A-Za-z]{3})/([0-9]{4}[WS])\)")
_COURSE_TYPE_RE = re.compile(r"(AG|EX|IK|KO|KS|KV|PJ|PR|PS|RE|SE|UE|VL|VO) (\S.*)")


def parse_kusss_ics(text: str, *, source: str = "kusss-ical") -> list[EventItem]:
    """Parse the feed into one ``EventItem`` per (not cancelled) VEVENT, in feed order.

    Raises ``SourceChanged`` if the text is not a complete calendar or breaks the key scheme.
    Messages never contain event contents, because they are shown in the UI and logged.
    """
    calendar = _load(text)
    items: list[EventItem] = []
    seen: set[str] = set()
    for event in calendar.walk("VEVENT"):
        uid = _text(event, "UID")
        if uid is None:
            raise SourceChanged("KUSSS calendar: an event has no UID.")
        if uid in seen:
            raise SourceChanged(f"KUSSS calendar: UID {uid!r} occurs more than once.")
        seen.add(uid)
        for name in _RECURRENCE_PROPERTIES:
            if name in event:
                raise SourceChanged(
                    f"KUSSS calendar: event {uid!r} has {name}, but recurring events are not "
                    "expected in this feed."
                )
        if (_text(event, "STATUS") or "").upper() == "CANCELLED":
            continue
        items.append(_item(event, uid, source))
    return items


def feed_window(items: Iterable[EventItem]) -> tuple[datetime, datetime] | None:
    """Earliest start and latest end of the items, or ``None`` if there are none."""
    starts: list[datetime] = []
    ends: list[datetime] = []
    for item in items:
        # Convert first: datetimes sharing a ZoneInfo are compared by wall clock, not by instant.
        starts.append(item.start.astimezone(UTC))
        ends.append(item.end.astimezone(UTC))
    return (min(starts), max(ends)) if starts else None


def _load(text: str) -> Any:
    text = text.removeprefix("\ufeff").strip()
    if not text:
        raise SourceChanged(
            "KUSSS calendar: empty response (the calendar link is probably invalid or replaced)."
        )
    try:
        calendar = Calendar.from_ical(text)
    except Exception as exc:
        # Mostly ValueError, but a damaged VTIMEZONE makes icalendar raise AttributeError or OSError.
        # "from None": icalendar quotes the input in its messages, which may be personal data.
        raise SourceChanged(
            f"KUSSS calendar: not a complete iCalendar file ({type(exc).__name__})."
        ) from None
    if calendar.name != "VCALENDAR":
        raise SourceChanged("KUSSS calendar: the response is not a VCALENDAR.")
    return calendar


def _item(event: Any, uid: str, source: str) -> EventItem:
    start, end = _times(event, uid)
    kind: EventKind = "other"
    for prefix, prefix_kind in _UID_KINDS:
        if uid.startswith(prefix):
            kind = prefix_kind
    location = _text(event, "LOCATION")
    return EventItem(
        source=source,
        source_id=uid,
        uid=uid,
        kind=kind,
        start=start,
        end=end,
        location=location,
        room=parse_room(location),
        description=_text(event, "DESCRIPTION"),
        **_summary(_text(event, "SUMMARY") or "", kind),
    )


def _summary(raw: str, kind: EventKind) -> dict[str, Any]:
    """``[LVA-Prüfung / ]<Title> / <Lecturer> / (<LVA>/<Term>)``, split from the right."""
    summary = " ".join(raw.split())
    parts = [part.strip() for part in _SEPARATOR_RE.split(summary)]
    ref = _COURSE_REF_RE.fullmatch(parts[-1])
    if len(parts) < 3 or ref is None:
        return {"title": summary or NO_TITLE}

    *title_parts, lecturer, _ = parts
    if kind == "exam" and len(title_parts) > 1 and title_parts[0] == _EXAM_TAG:
        title_parts = title_parts[1:]
    title = " / ".join(title_parts)
    course_type: str | None = None
    if typed := _COURSE_TYPE_RE.fullmatch(title):
        course_type, title = typed.groups()
    return {
        "title": title or NO_TITLE,
        "lecturer": lecturer or None,
        "lva_nr": f"{ref.group(1)}.{ref.group(2).upper()}",
        "term": ref.group(3),
        "course_type": course_type,
    }


def _times(event: Any, uid: str) -> tuple[datetime, datetime]:
    start = _when(event, "DTSTART", uid)
    if "DTEND" in event:
        return _to_utc(start), _to_utc(_when(event, "DTEND", uid))
    if "DURATION" in event:
        return _to_utc(start), _to_utc(start) + _value(event, "DURATION", uid, timedelta)
    if not isinstance(start, datetime):  # RFC 5545: a date without an end lasts one day
        return _to_utc(start), _to_utc(start + timedelta(days=1))
    raise SourceChanged(f"KUSSS calendar: event {uid!r} has no DTEND.")


def _when(event: Any, name: str, uid: str) -> date:
    """An aware ``datetime`` or, for an all-day value, a plain ``date``."""
    value = _value(event, name, uid, date)
    if isinstance(value, datetime) and value.tzinfo is None:
        if "TZID" in event[name].params:  # named, but neither known nor defined in the feed
            raise SourceChanged(f"KUSSS calendar: {name} of event {uid!r} has an unknown timezone.")
        return value.replace(tzinfo=VIENNA)  # floating time = local time in Linz
    return value


def _value[T](event: Any, name: str, uid: str, expected: type[T]) -> T:
    try:
        value = event.get(name).dt
    except (AttributeError, ValueError):  # missing, repeated (a list) or unparsable
        value = None
    if not isinstance(value, expected):
        raise SourceChanged(f"KUSSS calendar: {name} of event {uid!r} is missing or unreadable.")
    return value


def _to_utc(value: date) -> datetime:
    if not isinstance(value, datetime):
        value = datetime.combine(value, time.min, tzinfo=VIENNA)
    return value.astimezone(UTC)


def _text(event: Any, name: str) -> str | None:
    """Unescaped, stripped text. ``None`` if missing or blank; repeated properties are joined."""
    value = event.get(name)
    values = value if isinstance(value, list) else [] if value is None else [value]
    return "\n".join(filter(None, (str(v).strip() for v in values))) or None

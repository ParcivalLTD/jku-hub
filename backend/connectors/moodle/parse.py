"""Pure parsers for Moodle responses (no I/O).

Shapes: docs/research/moodle-ajax-shapes.md and docs/endpoints.md section 4. Required fields that
are missing or have the wrong type raise ``SourceChanged`` naming the field; unknown extra fields
are ignored. Error messages name fields and Moodle error codes only, never response values, so
they cannot leak a sesskey or token.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from html import unescape
from typing import Any, get_args
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

from icalendar import Calendar, vCategory, vDDDTypes

from backend.connectors.base import (
    AuthRequired,
    ConnectorError,
    CourseItem,
    DeadlineItem,
    DeadlineModule,
    SourceChanged,
)
from backend.core.policy import MOODLE_READ_FUNCTIONS

SOURCE_AJAX = "moodle-ajax"
SOURCE_ICAL = "moodle-ical"

_VIENNA = ZoneInfo("Europe/Vienna")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

# --- page HTML -----------------------------------------------------------------------------

_LOGOUT_LINK = "/login/logout.php?sesskey="
_SESSKEY_PATTERNS = (
    re.compile(r'"sesskey"\s*:\s*"([A-Za-z0-9]+)"'),  # M.cfg
    re.compile(r'name="sesskey"[^>]*?\bvalue="([A-Za-z0-9]+)"'),  # hidden form field
    re.compile(re.escape(_LOGOUT_LINK) + r"([A-Za-z0-9]+)"),
)


def extract_sesskey(html: str) -> str | None:
    """The page's sesskey. Guest pages have one too: check ``is_logged_in`` as well."""
    for pattern in _SESSKEY_PATTERNS:
        if match := pattern.search(html):
            return match[1]
    return None


def is_logged_in(html: str) -> bool:
    """True only for a real login. The logout link is the one marker guest pages lack."""
    return _LOGOUT_LINK in html


# --- AJAX envelope -------------------------------------------------------------------------

# Moodle core codes meaning "no usable login" (from Moodle itself, not verified against JKU).
_SESSION_ERRORS = frozenset(
    {
        "servicerequireslogin",
        "invalidsesskey",
        "sessionexpired",
        "requireloginerror",
        "sessionerroruser",
        "sessionerroruser2",
        "sessionipnomatch",
        "noguest",
    }
)
# Moodle error codes are lower-case words. Sesskeys and tokens contain digits or capitals, so
# they cannot pass this filter into an error message.
_PRINTABLE_CODE = re.compile(r"[a-z][a-z_]{0,39}")


def ajax_payload(method: str, args: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Body for ``/lib/ajax/service.php``. Only read-only functions are accepted."""
    if method not in MOODLE_READ_FUNCTIONS:
        raise ValueError(f"Moodle function {method!r} is not on the read-only allow-list")
    return [{"index": 0, "methodname": method, "args": dict(args)}]


def unwrap_ajax(payload: object) -> Any:
    """Return ``data`` of the first call, or raise ``AuthRequired`` / ``SourceChanged``."""
    if isinstance(payload, dict) and "errorcode" in payload:
        raise _ajax_error(payload["errorcode"])  # failure before any call was dispatched
    if not isinstance(payload, list) or not payload:
        raise SourceChanged("Moodle AJAX: expected a non-empty list of call results")
    first = _obj(payload[0], "AJAX result")
    if _bool(first, "error", "AJAX result"):
        exception = first.get("exception")
        raise _ajax_error(exception.get("errorcode") if isinstance(exception, dict) else None)
    return _field(first, "data", "AJAX result")


def _ajax_error(code: object) -> ConnectorError:
    if isinstance(code, str) and code in _SESSION_ERRORS:
        return AuthRequired(f"Moodle session is missing or expired ({code})")
    shown = code if isinstance(code, str) and _PRINTABLE_CODE.fullmatch(code) else "unknown error"
    return SourceChanged(f"Moodle refused an AJAX call ({shown})")


# --- courses -------------------------------------------------------------------------------


def parse_courses(data: object) -> list[CourseItem]:
    """``core_course_get_enrolled_courses_by_timeline_classification``."""
    courses = []
    for i, raw in enumerate(_list(_obj(data, "courses response"), "courses", "courses response")):
        where = f"courses[{i}]"
        course = _obj(raw, where)
        course_id = _int(course, "id", where)
        term, lva_nrs = _codes_of_course(course, where)
        progress = course.get("progress") if course.get("hasprogress") is True else None
        courses.append(
            CourseItem(
                source=SOURCE_AJAX,
                source_id=str(course_id),
                name=_plain(_str(course, "fullname", where)),
                short_name=_plain(_str(course, "shortname", where)),
                lva_nrs=lva_nrs,
                term=term,
                url=_clean_url(_str(course, "viewurl", where)),
                moodle_course_id=course_id,
                progress=progress if type(progress) is int else None,
            )
        )
    return courses


def next_offset(data: object) -> int:
    """Offset for the next page. Moodle has no "end" flag: stop on a page shorter than limit."""
    return _int(_obj(data, "courses response"), "nextoffset", "courses response")


def _codes_of_course(course: Mapping[str, Any], where: str) -> tuple[str | None, tuple[str, ...]]:
    """Codes from shortname, else idnumber (optional), else fullname."""
    idnumber = course.get("idnumber")
    found_term: str | None = None
    for text in (
        _str(course, "shortname", where),
        idnumber if isinstance(idnumber, str) else "",
        _str(course, "fullname", where),
    ):
        term, lva_nrs = parse_course_codes(text)
        found_term = found_term or term
        if lva_nrs:
            return term or found_term, lva_nrs
    return found_term, ()


# --- deadlines -----------------------------------------------------------------------------

_MODULES: Mapping[str, DeadlineModule] = {
    **{name: name for name in get_args(DeadlineModule)},
    "zoom": "meeting",
}


def parse_action_events(data: object) -> list[DeadlineItem]:
    """``core_calendar_get_action_events_by_timesort``.

    The title is the event's ``name`` (e.g. "X is due"), because the iCal feed only has that one.
    """
    deadlines = []
    for i, raw in enumerate(_list(_obj(data, "events response"), "events", "events response")):
        where = f"events[{i}]"
        event = _obj(raw, where)
        course = _obj(_field(event, "course", where), f"{where}.course")
        action = _obj(_field(event, "action", where), f"{where}.action")
        modulename = _field(event, "modulename", where)  # null for non-activity events
        term, lva_nrs = _codes_of_course(course, f"{where}.course")
        module = _MODULES.get(str(modulename), "other") if modulename else "other"
        start = _timestamp(event, "timesort", where)
        seconds = event.get("timeduration") if module == "meeting" else None
        deadlines.append(
            DeadlineItem(
                source=SOURCE_AJAX,
                source_id=str(_int(event, "id", where)),
                title=_plain(_str(event, "name", where)),
                due=start,
                module=module,
                course_name=_plain(_str(course, "fullname", f"{where}.course")),
                moodle_course_id=_int(course, "id", f"{where}.course"),
                lva_nrs=lva_nrs,
                term=term,
                url=_clean_url(_str(event, "url", where)),
                actionable=_bool(action, "actionable", f"{where}.action"),
                overdue=None if event.get("overdue") is None else _bool(event, "overdue", where),
                end=start + timedelta(seconds=seconds) if isinstance(seconds, int) else None,
            )
        )
    return deadlines


def last_event_id(data: object) -> int | None:
    """Paging id (``aftereventid`` of the next request); None if this page has no events."""
    response = _obj(data, "events response")
    if not _list(response, "events", "events response"):
        return None
    return _int(response, "lastid", "events response")


_EVENT_UID = re.compile(r"([0-9]+)@.+")


def parse_export_ics(text: str) -> list[DeadlineItem]:
    """Calendar export feed (``/calendar/export_execute.php``).

    Unlike the AJAX function, the feed has no module, no link and no submission state, and it can
    contain plain calendar events besides deadlines, so ``module`` is always "other". ``due`` is
    DTSTART: Moodle writes DTEND = DTSTART for due dates. ``course_name`` is CATEGORIES, i.e. the
    course short name.
    """
    calendar: Any = None
    try:
        calendar = Calendar.from_ical(text.lstrip("﻿"))
    except Exception:
        calendar = None  # raised below: icalendar's message quotes the content
    if not isinstance(calendar, Calendar):
        raise SourceChanged("Moodle calendar export is not a readable iCalendar file")

    deadlines = []
    for i, event in enumerate(calendar.walk("VEVENT")):
        where = f"VEVENT[{i}]"
        uid = _ics_text(event, "UID", where)
        category = _ics_categories(event)
        term, lva_nrs = parse_course_codes(category)
        event_uid = _EVENT_UID.fullmatch(uid)
        deadlines.append(
            DeadlineItem(
                source=SOURCE_ICAL,
                source_id=event_uid[1] if event_uid else uid,
                title=_plain(_ics_text(event, "SUMMARY", where)),
                due=_ics_start(event, where),
                course_name=category or None,
                lva_nrs=lva_nrs,
                term=term,
            )
        )
    return deadlines


def _ics_text(event: Any, name: str, where: str) -> str:
    value = event.get(name)
    if not isinstance(value, str) or not value.strip():
        raise SourceChanged(f"Moodle calendar export: {where}.{name} is missing")
    return str(value).strip()


def _ics_categories(event: Any) -> str:
    """Optional: events outside courses have none. One course name may contain commas."""
    value = event.get("CATEGORIES")
    groups = value if isinstance(value, list) else [value]
    cats = [str(cat) for group in groups if isinstance(group, vCategory) for cat in group.cats]
    return _plain(", ".join(cats))


def _ics_start(event: Any, where: str) -> datetime:
    prop = event.get("DTSTART")  # icalendar keeps unreadable values as another type
    value = prop.dt if isinstance(prop, vDDDTypes) else None
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day, tzinfo=_VIENNA)
    if not isinstance(value, datetime):
        raise SourceChanged(f"Moodle calendar export: {where}.DTSTART is missing or unreadable")
    if value.tzinfo is None:
        value = value.replace(tzinfo=_VIENNA)
    return value.astimezone(UTC)


# --- course codes --------------------------------------------------------------------------

MAX_RANGE = 50  # numbers per range
MAX_NUMBERS = 100  # numbers per text

_END = r"(?![0-9A-Za-z]|\.[0-9])"
_TAIL = rf"{_END}((?:[/-](?:[0-9]{{3}}\.[0-9]{{3}}|[0-9]{{1,6}}){_END})*)"
_COMPACT = re.compile(rf"(?<![0-9A-Za-z])(20[0-9]{{2}}[WS])([0-9]{{3}}\.?[0-9]{{3}}){_TAIL}")
_DOTTED = re.compile(rf"(?<![0-9A-Za-z.])([0-9]{{3}}\.[0-9]{{3}}){_TAIL}")
_SUFFIX = re.compile(r"([/-])([0-9.]+)")
_TERM = re.compile(r"(?<![0-9A-Za-z])(20[0-9]{2}[WS])(?![0-9A-Za-z])")


def parse_course_codes(text: str | None) -> tuple[str | None, tuple[str, ...]]:
    """Term and LVA numbers from a Moodle course code or name (examples are made up).

    * ``2030W123456``        -> 2030W, 123.456
    * ``2030W123450/6``      -> 123.450, 123.456
    * ``2030W123002/3/4/50`` -> 123.002, 123.003, 123.004, 123.050
    * ``2030W123523-529``    -> every number from 123.523 to 123.529
    * ``123.456 Name 2030W`` -> dotted numbers, if there is no compact code

    UNCONFIRMED: the meaning of suffixes and ranges is inferred from the format only, JKU does
    not document it. Assumptions: a suffix replaces the last digits of the number *before* it;
    "/" adds one number; "-" adds all numbers up to the new one. Treat the result as a hint for
    linking sources, not as fact.

    A backwards range or one over ``MAX_RANGE`` numbers is not expanded, and parsing of that code
    stops there; a text yields at most ``MAX_NUMBERS`` numbers. If a text has codes of several
    terms, only those of the first term count. Unparseable input gives ``(None, ())``; this never
    raises.
    """
    if not isinstance(text, str):
        return None, ()
    term: str | None = None
    numbers: list[str] = []
    for match in _COMPACT.finditer(text):
        term = term or match[1]
        if match[1] == term:
            numbers += _expand(match[2], match[3])
    if term is None:
        for match in _DOTTED.finditer(text):
            numbers += _expand(match[1], match[2])
        found = _TERM.search(text)
        term = found[1] if found else None
    unique = list(dict.fromkeys(numbers))[:MAX_NUMBERS]
    return term, tuple(f"{n[:3]}.{n[3:]}" for n in unique)


def _expand(base: str, tail: str) -> list[str]:
    current = base.replace(".", "")
    numbers = [current]
    for separator, suffix in _SUFFIX.findall(tail):
        digits = suffix.replace(".", "")
        target = current[: -len(digits)] + digits
        if separator == "-":
            low, high = int(current), int(target)
            if not low < high < low + MAX_RANGE:
                break
            numbers += [f"{n:06d}" for n in range(low + 1, high + 1)]
        else:
            numbers.append(target)
        current = target
    return numbers


# --- course state --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CourseActivity:
    id: int  # course module id (cmid)
    section_id: int
    name: str
    module: str  # "resource", "assign", "quiz", "label", …
    visible: bool  # shown to students at all
    user_visible: bool  # accessible to this user
    has_restrictions: bool = False
    url: str | None = None  # None e.g. for labels, which have no page


@dataclass(frozen=True, slots=True)
class CourseSection:
    id: int
    number: int
    title: str
    visible: bool
    activity_ids: tuple[int, ...] = ()  # display order; may name activities not in the state
    parent_section_id: int | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class CourseState:
    course_id: int
    sections: tuple[CourseSection, ...]
    activities: tuple[CourseActivity, ...]


def parse_course_state(data: object) -> CourseState:
    """``core_courseformat_get_state``, whose ``data`` is a JSON-encoded string."""
    if not isinstance(data, str):
        raise SourceChanged("Moodle course state: expected a JSON-encoded string")
    decoded: object = None
    try:
        decoded = json.loads(data)
    except (ValueError, RecursionError):
        decoded = None  # raised below: JSONDecodeError carries the whole document
    state = _obj(decoded, "course state")
    return CourseState(
        course_id=_int(_obj(_field(state, "course", "course state"), "course"), "id", "course"),
        sections=tuple(
            _section(raw, f"section[{i}]")
            for i, raw in enumerate(_list(state, "section", "course state"))
        ),
        activities=tuple(
            _activity(raw, f"cm[{i}]") for i, raw in enumerate(_list(state, "cm", "course state"))
        ),
    )


def _section(raw: object, where: str) -> CourseSection:
    section = _obj(raw, where)
    parent = section.get("parentsectionid")
    return CourseSection(
        id=_int(section, "id", where),
        number=_int(section, "number", where),
        title=_plain(_str(section, "title", where)),
        visible=_bool(section, "visible", where),
        activity_ids=tuple(
            _as_int(cmid, f"{where}.cmlist[{j}]")
            for j, cmid in enumerate(_list(section, "cmlist", where))
        ),
        parent_section_id=None if parent is None else _as_int(parent, f"{where}.parentsectionid"),
        url=_optional_url(section, "sectionurl"),
    )


def _activity(raw: object, where: str) -> CourseActivity:
    cm = _obj(raw, where)
    return CourseActivity(
        id=_int(cm, "id", where),
        section_id=_int(cm, "sectionid", where),
        name=_plain(_str(cm, "name", where)),
        module=_str(cm, "module", where),
        visible=_bool(cm, "visible", where),
        user_visible=_bool(cm, "uservisible", where),
        has_restrictions=cm.get("hascmrestrictions") is True,
        url=_optional_url(cm, "url"),
    )


# --- field access --------------------------------------------------------------------------


def _obj(value: object, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SourceChanged(f"Moodle response changed: {where} is not an object")
    return value


def _field(obj: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in obj:
        raise SourceChanged(f"Moodle response changed: required field {where}.{key} is missing")
    return obj[key]


def _wrong_type(path: str, expected: str) -> SourceChanged:
    return SourceChanged(f"Moodle response changed: {path} is not {expected}")


def _list(obj: Mapping[str, Any], key: str, where: str) -> list[Any]:
    value = _field(obj, key, where)
    if not isinstance(value, list):
        raise _wrong_type(f"{where}.{key}", "a list")
    return value


def _str(obj: Mapping[str, Any], key: str, where: str) -> str:
    value = _field(obj, key, where)
    if not isinstance(value, str):
        raise _wrong_type(f"{where}.{key}", "a string")
    return value


def _bool(obj: Mapping[str, Any], key: str, where: str) -> bool:
    value = _field(obj, key, where)
    if not isinstance(value, bool):
        raise _wrong_type(f"{where}.{key}", "true/false")
    return value


def _int(obj: Mapping[str, Any], key: str, where: str) -> int:
    return _as_int(_field(obj, key, where), f"{where}.{key}")


def _as_int(value: object, path: str) -> int:
    """Accept ints and numeric strings: Moodle uses both for ids."""
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
        return int(value)
    raise _wrong_type(path, "a number")


def _timestamp(obj: Mapping[str, Any], key: str, where: str) -> datetime:
    seconds = _int(obj, key, where)
    if not 0 < seconds < 2**33:  # 1970 to 2242: anything else is not a due date
        raise _wrong_type(f"{where}.{key}", "a plausible unix time")
    return _EPOCH + timedelta(seconds=seconds)


def _plain(text: str) -> str:
    """Moodle HTML-escapes names ("A &amp; B"); items hold plain text with single spaces."""
    return " ".join(unescape(text).split())


_SECRET_PARAMS = frozenset({"sesskey", "token", "authtoken"})


def _clean_url(url: str) -> str | None:
    """Keep http(s) links only, without secrets, because items are stored and shown."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    query = parse_qsl(parts.query, keep_blank_values=True)
    kept = [(k, v) for k, v in query if k.lower() not in _SECRET_PARAMS]
    return url if len(kept) == len(query) else parts._replace(query=urlencode(kept)).geturl()


def _optional_url(obj: Mapping[str, Any], key: str) -> str | None:
    value = obj.get(key)
    return _clean_url(value) if isinstance(value, str) else None

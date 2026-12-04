"""Moodle parsers. All fixtures are made up; see tests/fixtures/moodle."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from backend.connectors.base import AuthRequired, SourceChanged
from backend.connectors.moodle import parse
from backend.core import policy

FIXTURES = Path(__file__).parents[1] / "fixtures" / "moodle"
SECRET = "FakeKey123"


def text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def ajax(name: str) -> Any:
    return parse.unwrap_ajax(json.loads(text(name)))


# --- page HTML -----------------------------------------------------------------------------


def test_logged_in_page() -> None:
    html = text("dashboard_logged_in.html")
    assert parse.extract_sesskey(html) == "MadeUpKey1"
    assert parse.is_logged_in(html)


def test_guest_page_has_a_sesskey_but_is_not_logged_in() -> None:
    html = text("dashboard_guest.html")
    assert parse.extract_sesskey(html) == "GuestKey02"
    assert not parse.is_logged_in(html)


@pytest.mark.parametrize(
    "html",
    [
        "",
        '<a href="/login/logout.php">x</a>',  # no sesskey parameter: not the real logout link
        '<a href="/login/index.php?sesskey=MadeUpKey1">x</a>',
        '<a href="/logout.php?sesskey=MadeUpKey1">x</a>',
    ],
)
def test_not_logged_in(html: str) -> None:
    assert not parse.is_logged_in(html)


@pytest.mark.parametrize(
    "html",
    [
        'M.cfg = {"wwwroot":"x", "sesskey" : "MadeUpKey1"};',
        '<input type="hidden" name="sesskey" value="MadeUpKey1">',
        '<a href="https://moodle.example.org/login/logout.php?sesskey=MadeUpKey1">x</a>',
    ],
)
def test_sesskey_locations(html: str) -> None:
    assert parse.extract_sesskey(html) == "MadeUpKey1"


@pytest.mark.parametrize("html", ["", "<p>sesskey</p>", '{"sesskey":""}', '{"sesskey":null}'])
def test_no_sesskey(html: str) -> None:
    assert parse.extract_sesskey(html) is None


# --- AJAX envelope -------------------------------------------------------------------------


@pytest.mark.parametrize("method", sorted(policy.MOODLE_READ_FUNCTIONS))
def test_payload_is_what_the_policy_allows(method: str) -> None:
    args = {"offset": 0}
    payload = parse.ajax_payload(method, args)
    assert payload == [{"index": 0, "methodname": method, "args": {"offset": 0}}]
    policy.check("POST", f"https://moodle.jku.at/lib/ajax/service.php?info={method}", payload)
    args["offset"] = 5
    assert payload[0]["args"] == {"offset": 0}  # a copy


@pytest.mark.parametrize(
    "method",
    [
        "",
        "core_message_mark_notification_read",
        "core_courseformat_update_course",
        "tiny_autosave_update_session",
        "core_webservice_get_site_info ",
        "CORE_WEBSERVICE_GET_SITE_INFO",
        "core_webservice_get_site_info_extra",
    ],
)
def test_payload_refuses_other_methods(method: str) -> None:
    with pytest.raises(ValueError, match="allow-list"):
        parse.ajax_payload(method, {})


@pytest.mark.parametrize("data", [{"a": 1}, [], "{}", None])
def test_unwrap_returns_data_of_first_call(data: object) -> None:
    payload = [{"error": False, "data": data, "extra": 1}, {"error": True}]
    assert parse.unwrap_ajax(payload) == data


def error_payload(code: object) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = json.loads(text("ajax_error_login.json"))
    payload[0]["exception"]["errorcode"] = code
    return payload


def test_unwrap_login_error_fixture() -> None:
    with pytest.raises(AuthRequired) as info:
        ajax("ajax_error_login.json")
    assert "servicerequireslogin" in str(info.value)
    assert SECRET not in str(info.value)


SESSION_CODES = ["servicerequireslogin", "invalidsesskey", "sessionexpired", "requireloginerror"]


@pytest.mark.parametrize("code", SESSION_CODES)
def test_unwrap_session_errors(code: str) -> None:
    with pytest.raises(AuthRequired):
        parse.unwrap_ajax(error_payload(code))
    with pytest.raises(AuthRequired):  # failure before dispatch: a plain object
        parse.unwrap_ajax({"error": "Erfunden", "errorcode": code})


@pytest.mark.parametrize("code", ["invalidparameter", "cannotfindcourse", "", None, 7, SECRET])
def test_unwrap_other_errors(code: object) -> None:
    for payload in (error_payload(code), {"error": "Erfunden", "errorcode": code}):
        with pytest.raises(SourceChanged) as info:
            parse.unwrap_ajax(payload)
        assert SECRET not in str(info.value)
        assert "Erfunden" not in str(info.value)  # Moodle's own text is not echoed


def test_unwrap_names_a_harmless_error_code() -> None:
    with pytest.raises(SourceChanged, match="invalidparameter"):
        parse.unwrap_ajax(error_payload("invalidparameter"))


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        SECRET,
        f"<html>{SECRET}</html>",
        [None],
        [SECRET],
        [[]],
        [{}],
        [{"data": {}}],  # no error flag
        [{"error": False}],  # no data
        [{"error": SECRET, "data": {}}],
        [{"error": True}],
        [{"error": True, "exception": SECRET}],
        {"error": False, "data": SECRET},
    ],
)
def test_unwrap_unexpected_structure(payload: object) -> None:
    with pytest.raises(SourceChanged) as info:
        parse.unwrap_ajax(payload)
    assert SECRET not in str(info.value)


# --- strictness, shared by all JSON parsers ------------------------------------------------

STATE_FIELDS: list[tuple[str | int, ...]] = [
    ("course",),
    ("course", "id"),
    ("section",),
    ("section", 1, "id"),
    ("section", 1, "number"),
    ("section", 1, "title"),
    ("section", 1, "visible"),
    ("section", 1, "cmlist"),
    ("cm",),
    ("cm", 1, "id"),
    ("cm", 1, "sectionid"),
    ("cm", 1, "name"),
    ("cm", 1, "module"),
    ("cm", 1, "visible"),
    ("cm", 1, "uservisible"),
]
COURSE_FIELDS: list[tuple[str | int, ...]] = [
    ("courses",),
    ("courses", 1, "id"),
    ("courses", 1, "fullname"),
    ("courses", 1, "shortname"),
    ("courses", 1, "viewurl"),
]
EVENT_FIELDS: list[tuple[str | int, ...]] = [
    ("events",),
    ("events", 1, "id"),
    ("events", 1, "name"),
    ("events", 1, "modulename"),
    ("events", 1, "timesort"),
    ("events", 1, "url"),
    ("events", 1, "course"),
    ("events", 1, "course", "id"),
    ("events", 1, "course", "fullname"),
    ("events", 1, "course", "shortname"),
    ("events", 1, "action"),
    ("events", 1, "action", "actionable"),
]


def parse_state(data: object) -> object:
    return parse.parse_course_state(json.dumps(data))


def load_state() -> Any:
    return json.loads(ajax("ajax_course_state.json"))


CASES = [
    *[(parse.parse_courses, "ajax_courses.json", path) for path in COURSE_FIELDS],
    *[(parse.parse_action_events, "ajax_action_events.json", path) for path in EVENT_FIELDS],
    *[(parse_state, "ajax_course_state.json", path) for path in STATE_FIELDS],
    (parse.next_offset, "ajax_courses.json", ("nextoffset",)),
    (parse.last_event_id, "ajax_action_events.json", ("lastid",)),
    (parse.last_event_id, "ajax_action_events.json", ("events",)),
]


@pytest.mark.parametrize(("parser", "fixture", "path"), CASES)
def test_required_fields(
    parser: Callable[[object], object], fixture: str, path: tuple[str | int, ...]
) -> None:
    original = load_state() if parser is parse_state else ajax(fixture)
    parser(original)  # the untouched fixture parses

    missing, wrong = copy.deepcopy(original), copy.deepcopy(original)
    parent, parent_wrong = missing, wrong
    for step in path[:-1]:
        parent, parent_wrong = parent[step], parent_wrong[step]
    del parent[path[-1]]
    with pytest.raises(SourceChanged, match=rf"\.{path[-1]} is missing"):
        parser(missing)

    if path[-1] != "modulename":  # any unknown module is "other"
        parent_wrong[path[-1]] = 1.5
        with pytest.raises(SourceChanged, match=str(path[-1])):
            parser(wrong)


@pytest.mark.parametrize(
    "parser",
    [parse.parse_courses, parse.next_offset, parse.parse_action_events, parse.last_event_id],
)
@pytest.mark.parametrize("data", [None, [], "x", 1])
def test_not_an_object(parser: Callable[[object], object], data: object) -> None:
    with pytest.raises(SourceChanged, match="not an object"):
        parser(data)


def test_extra_fields_are_ignored() -> None:
    courses, events, state = (
        ajax("ajax_courses.json"),
        ajax("ajax_action_events.json"),
        load_state(),
    )
    expected = (
        parse.parse_courses(courses),
        parse.parse_action_events(events),
        parse_state(state),
    )
    for obj in (
        courses,
        courses["courses"][0],
        events,
        events["events"][0],
        events["events"][0]["course"],
        events["events"][0]["action"],
        state,
        state["course"],
        state["section"][0],
        state["cm"][0],
    ):
        obj["brandnew"] = {"x": [1]}
    assert expected == (
        parse.parse_courses(courses),
        parse.parse_action_events(events),
        parse_state(state),
    )


# --- courses -------------------------------------------------------------------------------


def test_parse_courses() -> None:
    data = ajax("ajax_courses.json")
    algebra, groups, meeting, dotted = parse.parse_courses(data)

    assert algebra.source == "moodle-ajax"
    assert (algebra.source_id, algebra.moodle_course_id) == ("90001", 90001)
    assert algebra.name == "123.456, VL Erfundene Algebra & Geometrie, Erika Beispiel"
    assert algebra.short_name == "2030W123456"
    assert (algebra.term, algebra.lva_nrs) == ("2030W", ("123.456",))
    assert algebra.url == "https://moodle.example.org/course/view.php?id=90001"
    assert algebra.progress == 40

    assert groups.lva_nrs == ("123.002", "123.003", "123.004", "123.050")
    assert groups.progress == 0  # hasprogress, nothing done yet

    assert (meeting.term, meeting.lva_nrs) == (None, ())
    assert meeting.progress is None  # hasprogress is false

    assert (dotted.term, dotted.lva_nrs) == ("2030S", ("987.654",))  # from the full name

    assert parse.next_offset(data) == 4


def test_course_codes_prefer_shortname_then_idnumber() -> None:
    data = ajax("ajax_courses.json")
    course = data["courses"][0]
    course["idnumber"] = "2030W222222"
    assert parse.parse_courses(data)[0].lva_nrs == ("123.456",)
    course["shortname"] = "ohne Code 2031S"
    assert parse.parse_courses(data)[0].lva_nrs == ("222.222",)
    assert parse.parse_courses(data)[0].term == "2030W"
    course["idnumber"] = None
    assert parse.parse_courses(data)[0].lva_nrs == ("123.456",)  # from the full name
    assert parse.parse_courses(data)[0].term == "2031S"  # only the shortname has a term


def test_no_courses() -> None:
    data = {"courses": [], "nextoffset": 0}
    assert parse.parse_courses(data) == []
    assert parse.next_offset(data) == 0


# --- deadlines from AJAX -------------------------------------------------------------------


def test_parse_action_events() -> None:
    data = ajax("ajax_action_events.json")
    assign, checkmark, feedback = parse.parse_action_events(data)

    assert (assign.source, assign.source_id) == ("moodle-ajax", "70001")
    assert assign.title == "Übung 1 & 2 ist fällig."
    assert assign.due == datetime(2030, 10, 26, 12, 0, tzinfo=UTC)
    assert assign.due.tzinfo is UTC
    assert assign.module == "assign"
    assert assign.moodle_course_id == 90001
    assert assign.course_name == "123.456, VL Erfundene Algebra & Geometrie, Erika Beispiel"
    assert (assign.term, assign.lva_nrs) == ("2030W", ("123.456",))
    assert assign.url == "https://moodle.example.org/mod/assign/view.php?id=71001"
    assert (assign.actionable, assign.overdue) == (True, False)

    assert checkmark.module == "checkmark"
    assert (checkmark.actionable, checkmark.overdue) == (False, True)
    assert feedback.module == "other"
    assert (feedback.term, feedback.lva_nrs) == (None, ())

    assert parse.last_event_id(data) == 70003


@pytest.mark.parametrize(
    ("modulename", "expected"),
    [(m, m) for m in ("assign", "quiz", "checkmark", "lesson", "workshop", "forum")]
    + [("h5pactivity", "other"), ("other", "other"), ("", "other"), (None, "other")],
)
def test_module_mapping(modulename: str | None, expected: str) -> None:
    data = ajax("ajax_action_events.json")
    data["events"][0]["modulename"] = modulename
    assert parse.parse_action_events(data)[0].module == expected


def test_due_is_timesort_not_timestart() -> None:
    data = ajax("ajax_action_events.json")
    data["events"][0]["timestart"] -= 3600
    assert parse.parse_action_events(data)[0].due == datetime(2030, 10, 26, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize("timesort", [0, -1, 10**15, True, "soon", None])
def test_implausible_timesort(timesort: object) -> None:
    data = ajax("ajax_action_events.json")
    data["events"][0]["timesort"] = timesort
    with pytest.raises(SourceChanged, match=r"events\[0\]\.timesort"):
        parse.parse_action_events(data)


def test_overdue_may_be_unknown_but_not_garbage() -> None:
    data = ajax("ajax_action_events.json")
    data["events"][0]["overdue"] = None
    del data["events"][1]["overdue"]
    assert [e.overdue for e in parse.parse_action_events(data)] == [None, None, False]
    data["events"][0]["overdue"] = "no"
    with pytest.raises(SourceChanged, match="overdue"):
        parse.parse_action_events(data)


@pytest.mark.parametrize("lastid", [None, 0])
def test_no_events(lastid: int | None) -> None:
    data: dict[str, Any] = {"events": [], "firstid": lastid, "lastid": lastid}
    assert parse.parse_action_events(data) == []
    assert parse.last_event_id(data) is None
    assert parse.last_event_id({"events": []}) is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://moodle.example.org/mod/quiz/view.php?id=1#x", "same"),
        (
            f"https://moodle.example.org/mod/quiz/view.php?id=1&sesskey={SECRET}&a=b",
            "https://moodle.example.org/mod/quiz/view.php?id=1&a=b",
        ),
        (f"https://moodle.example.org/x?authtoken={SECRET}", "https://moodle.example.org/x"),
        ("javascript:alert(1)", None),
        ("/mod/quiz/view.php?id=1", None),
        ("https://[broken", None),
        ("", None),
    ],
)
def test_links_are_safe_to_store_and_show(url: str, expected: str | None) -> None:
    data = ajax("ajax_action_events.json")
    data["events"][0]["url"] = url
    assert parse.parse_action_events(data)[0].url == (url if expected == "same" else expected)


def test_no_secret_from_unused_links_gets_into_items() -> None:
    assert "NeverStore1" in text("ajax_action_events.json")
    assert "NeverStore1" not in repr(parse.parse_action_events(ajax("ajax_action_events.json")))


# --- deadlines from iCal -------------------------------------------------------------------


def test_parse_export_ics() -> None:
    assign, checkmark, private, no_course = parse.parse_export_ics(text("export.ics"))

    assert (assign.source, assign.source_id) == ("moodle-ical", "70001")
    assert assign.title == "Übung 1 & 2 ist fällig."
    assert assign.due == datetime(2030, 10, 26, 12, 0, tzinfo=UTC)
    assert assign.due.tzinfo is UTC
    assert assign.module == "other"
    assert assign.course_name == "2030W123456"
    assert (assign.term, assign.lva_nrs) == ("2030W", ("123.456",))
    assert (assign.actionable, assign.overdue, assign.url) == (None, None, None)

    assert checkmark.lva_nrs == ("123.002", "123.003", "123.004", "123.050")

    assert private.source_id == "erfunden-ohne-nummer@moodle.example.org"
    assert private.course_name == "Treffpunkt, allgemein"
    assert (private.term, private.lva_nrs) == (None, ())
    assert private.due == datetime(2030, 11, 2, 8, 30, tzinfo=UTC)  # start, not end

    assert no_course.source_id == "70005"
    assert no_course.course_name is None


def test_ics_and_ajax_agree_on_the_same_event() -> None:
    from_ajax = {e.source_id: e for e in parse.parse_action_events(ajax("ajax_action_events.json"))}
    from_ical = {e.source_id: e for e in parse.parse_export_ics(text("export.ics"))}
    shared = from_ajax.keys() & from_ical.keys()
    assert shared == {"70001", "70002"}
    for key in shared:
        a, b = from_ajax[key], from_ical[key]
        assert (a.title, a.due, a.lva_nrs, a.term) == (b.title, b.due, b.lva_nrs, b.term)


@pytest.mark.parametrize("bom", ["", "﻿"])
def test_ics_line_endings_and_bom(bom: str) -> None:
    crlf = bom + text("export.ics").replace("\n", "\r\n")
    assert parse.parse_export_ics(crlf) == parse.parse_export_ics(text("export.ics"))


def ics(*lines: str) -> str:
    body = "\n".join(["BEGIN:VEVENT", *lines, "END:VEVENT"])
    return f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:x\n{body}\nEND:VCALENDAR\n"


@pytest.mark.parametrize(
    ("dtstart", "expected"),
    [
        ("DTSTART:20300701T120000Z", datetime(2030, 7, 1, 12, 0, tzinfo=UTC)),
        ("DTSTART;TZID=Europe/Vienna:20300701T120000", datetime(2030, 7, 1, 10, 0, tzinfo=UTC)),
        ("DTSTART:20300701T120000", datetime(2030, 7, 1, 10, 0, tzinfo=UTC)),  # floating: Vienna
        ("DTSTART;VALUE=DATE:20300701", datetime(2030, 6, 30, 22, 0, tzinfo=UTC)),
    ],
)
def test_ics_times_become_utc(dtstart: str, expected: datetime) -> None:
    (item,) = parse.parse_export_ics(ics("UID:1@x", "SUMMARY:Erfunden", dtstart))
    assert item.due == expected
    assert item.due.tzinfo is UTC


@pytest.mark.parametrize(
    ("uid", "expected"),
    [
        ("70001@moodle.example.org", "70001"),
        ("70001", "70001"),
        ("70001@", "70001@"),
        ("a70001@moodle.example.org", "a70001@moodle.example.org"),
        ("7-1@moodle.example.org", "7-1@moodle.example.org"),
    ],
)
def test_ics_source_id(uid: str, expected: str) -> None:
    (item,) = parse.parse_export_ics(ics(f"UID:{uid}", "SUMMARY:x", "DTSTART:20300701T120000Z"))
    assert item.source_id == expected


EVENT_LINES = {"UID": "UID:1@x", "SUMMARY": "SUMMARY:x", "DTSTART": "DTSTART:20300701T120000Z"}


@pytest.mark.parametrize("name", EVENT_LINES)
def test_ics_required_properties(name: str) -> None:
    lines = [line for key, line in EVENT_LINES.items() if key != name]
    with pytest.raises(SourceChanged, match=rf"VEVENT\[0\]\.{name}"):
        parse.parse_export_ics(ics(*lines))
    with pytest.raises(SourceChanged, match=rf"VEVENT\[0\]\.{name}"):  # empty or unreadable
        parse.parse_export_ics(ics(*lines, f"{name}:" + ("2030XX" if name == "DTSTART" else "")))


def test_ics_empty_calendar() -> None:
    empty = "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:x\nEND:VCALENDAR\n"
    assert parse.parse_export_ics(empty) == []


@pytest.mark.parametrize(
    "content",
    [
        "",
        f"<html>{SECRET}</html>",
        f"Invalid authentication {SECRET}",
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:1@x\n",  # truncated
        "BEGIN:VEVENT\nUID:1@x\nSUMMARY:x\nDTSTART:20300701T120000Z\nEND:VEVENT\n",
    ],
)
def test_ics_unreadable(content: str) -> None:
    with pytest.raises(SourceChanged, match="iCalendar") as info:
        parse.parse_export_ics(content)
    assert SECRET not in str(info.value)
    assert info.value.__context__ is None  # icalendar's error quotes the content


# --- course codes --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "term", "numbers"),
    [
        ("2030W123456", "2030W", "123.456"),
        ("2030S123456", "2030S", "123.456"),
        ("2030W123450/6", "2030W", "123.450 123.456"),
        ("2030W123002/3/4/50", "2030W", "123.002 123.003 123.004 123.050"),
        ("2030W123310-3", "2030W", "123.310 123.311 123.312 123.313"),
        ("2030W000002/3", "2030W", "000.002 000.003"),  # leading zeros survive
        ("2030W123450/123", "2030W", "123.450 123.123"),
        ("2030W123450/654321", "2030W", "123.450 654.321"),
        ("2030W123450/60/1", "2030W", "123.450 123.460 123.461"),  # relative to the one before
        ("2030W123310-2/20", "2030W", "123.310 123.311 123.312 123.320"),
        ("2030W123450/0/0", "2030W", "123.450"),  # no duplicates
        ("2030W123.456", "2030W", "123.456"),
        ("2030W123450/123.456", "2030W", "123.450 123.456"),
        ("2030W123456_1", "2030W", "123.456"),  # course copy
        ("Kurs (2030W123450/6)", "2030W", "123.450 123.456"),
        ("2030W123456, 2030W123460", "2030W", "123.456 123.460"),
        ("2030W123456 2031S123460", "2030W", "123.456"),  # first term only
        ("123.456", None, "123.456"),
        ("123.456, VL Erfunden, 2030W", "2030W", "123.456"),
        ("VL Erfunden (123.456/2030W)", "2030W", "123.456"),
        ("123.456,123.457 und 123.458.", None, "123.456 123.457 123.458"),
        ("123.450/6 Erfunden", None, "123.450 123.456"),
        ("2030W", "2030W", ""),
        ("Erfundene Einführung 2030W", "2030W", ""),
    ],
)
def test_course_codes(code: str, term: str | None, numbers: str) -> None:
    assert parse.parse_course_codes(code) == (term, tuple(numbers.split()))


def test_course_code_range() -> None:
    expected = tuple(f"123.{n}" for n in range(523, 530))
    assert parse.parse_course_codes("2030W123523-529") == ("2030W", expected)


@pytest.mark.parametrize(
    "code",
    [
        None,
        "",
        "   ",
        "Fantasie-Treffpunkt",
        "2030",
        "2030X123456",
        "2030W12345",  # too short
        "2030W1234567",  # too long
        "x2030W123456",
        "2030W123456a",
        "the 2030s",
        "1.123.456",
        "123.456.789",
        "192.168.100.200",
        "a123.456",
        "123.4567",
        "01.02.2030",
        "/-/-/",
        "\x00\ud800",
        "２０３０W１２３４５６",  # noqa: RUF001 - full-width digits are not a code
    ],
)
def test_unparseable_codes(code: str | None) -> None:
    assert parse.parse_course_codes(code) == (None, ())


@pytest.mark.parametrize("value", [5, b"2030W123456", ["2030W123456"]])
def test_codes_never_raise_on_other_types(value: Any) -> None:
    assert parse.parse_course_codes(value) == (None, ())


@pytest.mark.parametrize(
    ("code", "numbers"),
    [
        ("2030W123456/1234567", "123.456"),  # suffix longer than a number
        ("2030W123456/7b", "123.456"),
        ("2030W123456/", "123.456"),
        ("2030W123456//7", "123.456"),
        ("2030W123529-3", "123.529"),  # backwards
        ("2030W123529-529", "123.529"),
        ("2030W123529-3/4", "123.529"),  # nothing after a range that makes no sense
        ("2030W123000-999", "123.000"),  # too large
        ("2030W123456-2031", "123.456"),
    ],
)
def test_doubtful_suffixes_are_not_expanded(code: str, numbers: str) -> None:
    assert parse.parse_course_codes(code) == ("2030W", tuple(numbers.split()))


def test_range_cap_boundary() -> None:
    assert parse.MAX_RANGE == 50
    assert len(parse.parse_course_codes("2030W123000-049")[1]) == 50
    assert len(parse.parse_course_codes("2030W123000-050")[1]) == 1


def test_total_cap() -> None:
    code = "2030W123000-049/100-149/200-249"
    _, numbers = parse.parse_course_codes(code)
    assert len(numbers) == parse.MAX_NUMBERS == 100
    assert numbers[-1] == "123.149"


# --- course state --------------------------------------------------------------------------


def test_parse_course_state() -> None:
    state = parse.parse_course_state(ajax("ajax_course_state.json"))
    assert state.course_id == 90001

    general, week, empty = state.sections
    assert (general.id, general.number, general.title) == (50000, 0, "Allgemeines")
    assert week.title == "Woche 1 & 2"
    assert week.activity_ids == (60004, 60003)  # display order
    assert week.url == "https://moodle.example.org/course/section.php?id=50001"
    assert week.parent_section_id is None
    assert (empty.visible, empty.activity_ids) == (False, ())

    forum, label, slides, assign = state.activities
    assert forum.module == "forum"
    assert label.url is None  # labels have no page
    assert slides == parse.CourseActivity(
        id=60003,
        section_id=50001,
        name="Folien Teil 1 & 2",
        module="resource",
        visible=True,
        user_visible=True,
        has_restrictions=False,
        url="https://moodle.example.org/mod/resource/view.php?id=60003",
    )
    assert (assign.user_visible, assign.has_restrictions) == (False, True)


def test_course_state_subsection() -> None:
    data = load_state()
    data["section"][2]["parentsectionid"] = "50001"
    state = parse.parse_course_state(json.dumps(data))
    assert state.sections[2].parent_section_id == 50001
    data["section"][2]["parentsectionid"] = "x"
    with pytest.raises(SourceChanged, match="parentsectionid"):
        parse.parse_course_state(json.dumps(data))


def test_course_state_ids_must_be_numeric() -> None:
    data = load_state()
    data["section"][1]["cmlist"][1] = SECRET
    with pytest.raises(SourceChanged, match=r"section\[1\]\.cmlist\[1\]") as info:
        parse.parse_course_state(json.dumps(data))
    assert SECRET not in str(info.value)


@pytest.mark.parametrize("data", [None, {}, [], 1, {"course": {}, "section": [], "cm": []}])
def test_course_state_must_be_a_string(data: object) -> None:
    with pytest.raises(SourceChanged, match="JSON-encoded string"):
        parse.parse_course_state(data)


@pytest.mark.parametrize("data", ["", SECRET, "{", "[]", "null", "[" * 200_000])
def test_course_state_bad_json(data: str) -> None:
    with pytest.raises(SourceChanged, match="course state") as info:
        parse.parse_course_state(data)
    assert SECRET not in str(info.value)
    assert info.value.__context__ is None  # JSONDecodeError carries the whole document


def test_course_state_rejects_non_object_entries() -> None:
    for key in ("section", "cm"):
        data = load_state()
        data[key][0] = "x"
        with pytest.raises(SourceChanged, match=rf"{key}\[0\]"):
            parse.parse_course_state(json.dumps(data))

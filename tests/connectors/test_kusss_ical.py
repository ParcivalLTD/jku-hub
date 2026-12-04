"""KUSSS calendar feed parser. All data here and in the fixture is invented."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from backend.connectors.base import EventItem, SourceChanged
from backend.connectors.kusss.ical import feed_window, parse_kusss_ics
from backend.core.rooms import parse_room

FIXTURE = Path(__file__).parents[1] / "fixtures" / "kusss" / "synthetic.ics"
VIENNA = ZoneInfo("Europe/Vienna")

START = "DTSTART;TZID=Europe/Vienna:20301105T101500"
END = "DTEND;TZID=Europe/Vienna:20301105T114500"
SUMMARY = "SUMMARY:Drachenkunde / Zefira Mondlicht / (900001/2030W)"
COURSE_UID = "at-jku-kusss-coursedate-1"
EXAM_UID = "at-jku-kusss-exam-1"


def fixture_text() -> str:
    # git may check the file out with either line ending; the feed uses CRLF.
    return "\r\n".join(FIXTURE.read_text(encoding="utf-8").splitlines()) + "\r\n"


def vevent(*lines: str, uid: str | None = COURSE_UID) -> list[str]:
    return ["BEGIN:VEVENT", *([f"UID:{uid}"] if uid else []), *lines, "END:VEVENT"]


def ics(*events: list[str], timezone: tuple[str, ...] = ()) -> str:
    body = [line for event in events for line in event]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//x//", *timezone, *body, "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


def parse_one(*lines: str, uid: str = COURSE_UID) -> EventItem:
    (item,) = parse_kusss_ics(ics(vevent(*lines, uid=uid)))
    return item


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


# --- the whole fixture ---------------------------------------------------------------------


def test_fixture_is_parsed_completely() -> None:
    assert parse_kusss_ics(fixture_text()) == [
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-coursedate-9000001",
            uid="at-jku-kusss-coursedate-9000001",
            kind="course",
            title="Drachenkunde 1",
            start=utc(2030, 3, 29, 9, 15),  # CET
            end=utc(2030, 3, 29, 10, 45),
            lva_nr="900.001",
            term="2030S",
            lecturer="Zefira Mondlicht",
            course_type="VL",
            location="HS 1",
            room=parse_room("HS 1"),
        ),
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-coursedate-9000002",
            uid="at-jku-kusss-coursedate-9000002",
            kind="course",
            title="Drachenkunde 1",
            start=utc(2030, 4, 5, 8, 15),  # CEST: same wall clock, one hour earlier in UTC
            end=utc(2030, 4, 5, 9, 45),
            lva_nr="900.001",
            term="2030S",
            lecturer="Zefira Mondlicht",
            course_type="VL",
            location="HS 1",
            room=parse_room("HS 1"),
        ),
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-coursedate-9000003",
            uid="at-jku-kusss-coursedate-9000003",
            kind="course",
            title="Überlängen & Größenmaße für außergewöhnlich süße Märchenfiguren",
            start=utc(2030, 10, 8, 6, 30),
            end=utc(2030, 10, 8, 8, 0),
            lva_nr="900.WUX",
            term="2030W",
            lecturer="Öbürün Äßling",
            course_type="UE",
            location="MT 226/1",
            room=parse_room("MT 226/1"),
            description="Bitte Würfel, Zauberstab und\nUmhang mitbringen; Schluß um 10 Uhr",
        ),
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-coursedate-9000004",
            uid="at-jku-kusss-coursedate-9000004",
            kind="course",
            title="Einhornpflege / Vertiefung A/B",
            start=utc(2030, 10, 28, 16, 30),
            end=utc(2030, 10, 28, 18, 0),
            lva_nr="900.002",
            term="2030W",
            lecturer="Korbinian Nebelhorn",
        ),
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-exam-9000005",
            uid="at-jku-kusss-exam-9000005",
            kind="exam",
            title="Drachenkunde 1",
            start=utc(2031, 1, 15, 13, 0),
            end=utc(2031, 1, 15, 14, 30),
            lva_nr="900.001",
            term="2030S",
            lecturer="Zefira Mondlicht",
            course_type="VL",
            location="S3 Z17",
            room=parse_room("S3 Z17"),
        ),
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-exam-9000006",
            uid="at-jku-kusss-exam-9000006",
            kind="exam",
            title="Einhornpflege / Vertiefung A/B",
            start=utc(2031, 1, 16, 8, 0),
            end=utc(2031, 1, 16, 9, 30),
            lva_nr="900.002",
            term="2030W",
            lecturer="Korbinian Nebelhorn",
            location="Festsaal im Wolkenschloss",
            room=parse_room("Festsaal im Wolkenschloss"),
        ),
        EventItem(
            source="kusss-ical",
            source_id="at-jku-kusss-something-new-9000007",
            uid="at-jku-kusss-something-new-9000007",
            kind="other",
            title="Tag der offenen Drachenhöhle",
            start=utc(2031, 2, 1, 11, 0),
            end=utc(2031, 2, 1, 12, 0),
            location="K 034D",
            room=parse_room("K 034D"),
        ),
    ]


def test_fixture_exercises_the_tricky_parts() -> None:
    """Guards the fixture itself: without these the test above would prove less."""
    text = fixture_text()
    timezone, events = text.split("END:VTIMEZONE")
    assert "\r\nRRULE:" in timezone and "\r\nRDATE:" in timezone
    assert "RRULE" not in events and "RDATE" not in events
    assert "\r\n " in events and "\r\n\t" in events  # folded lines


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_line_endings_bom_and_padding_do_not_matter(newline: str) -> None:
    text = fixture_text().replace("\r\n", newline)
    expected = parse_kusss_ics(fixture_text())
    assert parse_kusss_ics(text) == expected
    assert parse_kusss_ics("\ufeff" + text) == expected
    assert parse_kusss_ics(f"{newline}{text}{newline}{newline}") == expected


def test_source_is_passed_through() -> None:
    assert parse_one(START, END, SUMMARY).source == "kusss-ical"
    (item,) = parse_kusss_ics(ics(vevent(START, END, SUMMARY)), source="kusss-export")
    assert item.source == "kusss-export"


# --- UID → kind ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("uid", "kind"),
    [
        ("at-jku-kusss-coursedate-4711", "course"),
        ("at-jku-kusss-exam-4711", "exam"),
        ("at-jku-kusss-examination-4711", "other"),
        ("x-at-jku-kusss-exam-4711", "other"),
        ("4711@example.invalid", "other"),
    ],
)
def test_kind_and_source_id_come_from_the_uid(uid: str, kind: str) -> None:
    item = parse_one(START, END, SUMMARY, uid=uid)
    assert (item.kind, item.source_id, item.uid) == (kind, uid, uid)


def test_same_course_on_several_dates_stays_separate() -> None:
    items = parse_kusss_ics(
        ics(vevent(START, END, SUMMARY, uid="a"), vevent(START, END, SUMMARY, uid="b"))
    )
    assert [i.source_id for i in items] == ["a", "b"]


# --- SUMMARY -------------------------------------------------------------------------------


def fields(item: EventItem) -> tuple[str, str | None, str | None, str | None, str | None]:
    return item.title, item.course_type, item.lecturer, item.lva_nr, item.term


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        (
            "Drachenkunde / Zefira Mondlicht / (900001/2030W)",
            ("Drachenkunde", None, "Zefira Mondlicht", "900.001", "2030W"),
        ),
        (  # the title contains the separator: split from the right
            "A / B / C / Zefira Mondlicht / (900001/2030S)",
            ("A / B / C", None, "Zefira Mondlicht", "900.001", "2030S"),
        ),
        (  # a slash without spaces is not a separator
            "TCP/IP/ für /Drachen / Zefira Mondlicht / (900001/2030W)",
            ("TCP/IP/ für /Drachen", None, "Zefira Mondlicht", "900.001", "2030W"),
        ),
        (  # parentheses that look like the course reference, but inside the title
            "Alt (900009/2029W) / Zefira Mondlicht / (900001/2030W)",
            ("Alt (900009/2029W)", None, "Zefira Mondlicht", "900.001", "2030W"),
        ),
        (
            "Drachenkunde / Mondlicht\\, Zefira\\; Nebelhorn\\, K. / (900ABC/2030W)",
            ("Drachenkunde", None, "Mondlicht, Zefira; Nebelhorn, K.", "900.ABC", "2030W"),
        ),
        (
            "Drachenkunde / Zefira Mondlicht / (900a1c/2030W)",
            ("Drachenkunde", None, "Zefira Mondlicht", "900.A1C", "2030W"),
        ),
        ("KV Feenstaub / X / (900001/2030W)", ("Feenstaub", "KV", "X", "900.001", "2030W")),
        ("SE A / B / X / (900001/2030W)", ("A / B", "SE", "X", "900.001", "2030W")),
        # not a course type: no space, unknown, lower case, or nothing after it
        ("VLAN-Zauber / X / (900001/2030W)", ("VLAN-Zauber", None, "X", "900.001", "2030W")),
        ("XY Zauber / X / (900001/2030W)", ("XY Zauber", None, "X", "900.001", "2030W")),
        ("ue Zauber / X / (900001/2030W)", ("ue Zauber", None, "X", "900.001", "2030W")),
        ("VL / X / (900001/2030W)", ("VL", None, "X", "900.001", "2030W")),
        # no lecturer assigned yet
        ("Drachenkunde /  / (900001/2030W)", ("Drachenkunde", None, None, "900.001", "2030W")),
        ("Drachenkunde / / (900001/2030W)", ("Drachenkunde", None, None, "900.001", "2030W")),
        # stray whitespace and line breaks
        (
            "Drachen\\nkunde  1 / Zefira  Mondlicht / (900001/2030W) ",
            ("Drachen kunde 1", None, "Zefira Mondlicht", "900.001", "2030W"),
        ),
        # only exams have the extra leading part
        (
            "LVA-Prüfung / Drachenkunde / X / (900001/2030W)",
            ("LVA-Prüfung / Drachenkunde", None, "X", "900.001", "2030W"),
        ),
    ],
)
def test_course_summary(summary: str, expected: tuple[str | None, ...]) -> None:
    assert fields(parse_one(START, END, f"SUMMARY:{summary}")) == expected


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        (
            "LVA-Prüfung / Drachenkunde / X / (900001/2030W)",
            ("Drachenkunde", None, "X", "900.001", "2030W"),
        ),
        (
            "LVA-Prüfung / A / B / X / (900001/2030W)",
            ("A / B", None, "X", "900.001", "2030W"),
        ),
        (
            "LVA-Prüfung / VL A / B / X / (900001/2030W)",
            ("A / B", "VL", "X", "900.001", "2030W"),
        ),
        (  # the extra part is missing: nothing may be cut off the title
            "Drachenkunde / X / (900001/2030W)",
            ("Drachenkunde", None, "X", "900.001", "2030W"),
        ),
        (  # an unknown extra part is kept rather than dropped
            "Fachprüfung / Drachenkunde / X / (900001/2030W)",
            ("Fachprüfung / Drachenkunde", None, "X", "900.001", "2030W"),
        ),
        (
            "LVA-Prüfung / X / (900001/2030W)",
            ("LVA-Prüfung", None, "X", "900.001", "2030W"),
        ),
    ],
)
def test_exam_summary(summary: str, expected: tuple[str | None, ...]) -> None:
    item = parse_one(START, END, f"SUMMARY:{summary}", uid=EXAM_UID)
    assert fields(item) == expected


@pytest.mark.parametrize("uid", [COURSE_UID, EXAM_UID, "other-1"])
@pytest.mark.parametrize(
    "summary",
    [
        "Tag der offenen Tür",
        "VL Drachenkunde",
        "Drachenkunde / Zefira Mondlicht",
        "Drachenkunde / (900001/2030W)",
        "(900001/2030W)",
        "Drachenkunde / Zefira Mondlicht / (900001/2030W) verschoben",
        "Drachenkunde / Zefira Mondlicht / 900001/2030W",
        "Drachenkunde / Zefira Mondlicht / (900.001/2030W)",
        "Drachenkunde / Zefira Mondlicht / (90001/2030W)",
        "Drachenkunde / Zefira Mondlicht / (9000011/2030W)",
        "Drachenkunde / Zefira Mondlicht / (900001/2030X)",
        "Drachenkunde / Zefira Mondlicht / (900001)",
        "Drachenkunde / Zefira Mondlicht / (٩٢٢٢٢٢/٢٣٣٢W)",  # non-ASCII digits
        "Drachenkunde / Zefira Mondlicht / ()",
        "LVA-Prüfung / Drachenkunde",
        " / / ".strip(),
        "/",
        "((((",
    ],
)
def test_odd_summary_falls_back_to_the_text(summary: str, uid: str) -> None:
    item = parse_one(START, END, f"SUMMARY:{summary}", uid=uid)
    assert fields(item) == (summary, None, None, None, None)
    assert item.start == utc(2030, 11, 5, 9, 15)


@pytest.mark.parametrize("lines", [(), ("SUMMARY:",), ("SUMMARY:   ",)])
def test_missing_summary_does_not_crash(lines: tuple[str, ...]) -> None:
    assert fields(parse_one(START, END, *lines)) == ("(no title)", None, None, None, None)


# --- LOCATION / DESCRIPTION ----------------------------------------------------------------


def test_location_and_room() -> None:
    item = parse_one(START, END, SUMMARY, "LOCATION:HS 18")
    assert item.location == "HS 18"
    assert item.room is not None
    assert (item.room.raw, item.room.code, item.room.alias) == ("HS 18", "S3 Z17", "HS 18")


def test_unknown_room_keeps_the_location() -> None:
    item = parse_one(START, END, SUMMARY, "LOCATION:Höhle 3\\, Wolkenschloss")
    assert item.location == "Höhle 3, Wolkenschloss"
    assert item.room is not None
    assert (item.room.raw, item.room.code) == ("Höhle 3, Wolkenschloss", None)
    assert item.room.map_url is None


@pytest.mark.parametrize("lines", [(), ("LOCATION:", "DESCRIPTION:"), ("LOCATION:  ",)])
def test_missing_location_and_description(lines: tuple[str, ...]) -> None:
    item = parse_one(START, END, SUMMARY, *lines)
    assert (item.location, item.room, item.description) == (None, None, None)


def test_repeated_text_property_is_not_dropped() -> None:
    item = parse_one(START, END, SUMMARY, "DESCRIPTION:eins", "DESCRIPTION:zwei")
    assert item.description == "eins\nzwei"


# --- time ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "real_hours"),
    [
        ("20300330T010000", "20300330T040000", 3),
        ("20300331T010000", "20300331T040000", 2),  # clocks go forward
        ("20301027T010000", "20301027T040000", 4),  # clocks go back
    ],
)
def test_duration_across_dst_change(start: str, end: str, real_hours: int) -> None:
    item = parse_one(
        f"DTSTART;TZID=Europe/Vienna:{start}", f"DTEND;TZID=Europe/Vienna:{end}", SUMMARY
    )
    assert item.end - item.start == timedelta(hours=real_hours)


@pytest.mark.parametrize(
    ("day", "offset_hours"), [("20300329", 1), ("20300405", 2), ("20301025", 2), ("20301028", 1)]
)
def test_wall_clock_is_stable_around_dst_changes(day: str, offset_hours: int) -> None:
    item = parse_one(
        f"DTSTART;TZID=Europe/Vienna:{day}T101500",
        f"DTEND;TZID=Europe/Vienna:{day}T114500",
        SUMMARY,
    )
    local = item.start.astimezone(VIENNA)
    assert local.strftime("%Y%m%dT%H%M") == f"{day}T1015"
    assert local.utcoffset() == timedelta(hours=offset_hours)


def test_all_datetimes_are_aware() -> None:
    for item in parse_kusss_ics(fixture_text()):
        assert item.start.utcoffset() is not None
        assert item.end.utcoffset() is not None


def test_utc_times() -> None:
    item = parse_one("DTSTART:20300701T080000Z", "DTEND:20300701T093000Z", SUMMARY)
    assert (item.start, item.end) == (utc(2030, 7, 1, 8), utc(2030, 7, 1, 9, 30))


def test_floating_times_are_local_to_vienna() -> None:
    item = parse_one("DTSTART:20300701T080000", "DTEND:20300701T093000", SUMMARY)
    assert (item.start, item.end) == (utc(2030, 7, 1, 6), utc(2030, 7, 1, 7, 30))


def test_duration_instead_of_dtend() -> None:
    item = parse_one("DTSTART;TZID=Europe/Vienna:20300331T010000", "DURATION:PT3H", SUMMARY)
    assert (item.start, item.end) == (utc(2030, 3, 31, 0), utc(2030, 3, 31, 3))


@pytest.mark.parametrize("end", [(), ("DTEND;VALUE=DATE:20300702",)])
def test_all_day_event_covers_the_vienna_day(end: tuple[str, ...]) -> None:
    item = parse_one("DTSTART;VALUE=DATE:20300701", *end, SUMMARY)
    assert (item.start, item.end) == (utc(2030, 6, 30, 22), utc(2030, 7, 1, 22))


def test_timezone_defined_only_by_the_feed() -> None:
    timezone = (
        "BEGIN:VTIMEZONE",
        "TZID:Drachenland",
        "BEGIN:STANDARD",
        "DTSTART:19700101T000000",
        "TZOFFSETFROM:+0300",
        "TZOFFSETTO:+0300",
        "END:STANDARD",
        "END:VTIMEZONE",
    )
    event = vevent(
        "DTSTART;TZID=Drachenland:20300701T080000",
        "DTEND;TZID=Drachenland:20300701T093000",
        SUMMARY,
    )
    (item,) = parse_kusss_ics(ics(event, timezone=timezone))
    assert (item.start, item.end) == (utc(2030, 7, 1, 5), utc(2030, 7, 1, 6, 30))


@pytest.mark.parametrize(
    "lines",
    [
        (END,),
        (START,),
        ("DTSTART:morgen", END),
        (START, "DTEND:spaeter"),
        (START, START, END),
        (START, "DURATION:lange"),
        ("DTSTART;TZID=Nirgendwo/Land:20301105T101500", END),
        (START, "DTEND;TZID=Nirgendwo/Land:20301105T114500"),
        ("DTSTART;VALUE=TIME:101500", END),
    ],
)
def test_unusable_times_raise(lines: tuple[str, ...]) -> None:
    with pytest.raises(SourceChanged, match=COURSE_UID):
        parse_kusss_ics(ics(vevent(*lines, SUMMARY)))


# --- format changes must be loud -----------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "RRULE:FREQ=WEEKLY;COUNT=3",
        "RRULE:FREQ=UNSINN",  # unparsable, but still a recurrence
        "RDATE;TZID=Europe/Vienna:20301112T101500",
        "EXDATE;TZID=Europe/Vienna:20301112T101500",
        "RECURRENCE-ID;TZID=Europe/Vienna:20301112T101500",
    ],
)
def test_recurrence_raises(line: str) -> None:
    ok = vevent(START, END, SUMMARY, uid="ok")
    recurring = vevent(START, END, SUMMARY, line, uid="recurring-uid")
    with pytest.raises(SourceChanged) as info:
        parse_kusss_ics(ics(ok, recurring))
    assert "recurring-uid" in str(info.value)
    assert line.split(":")[0].split(";")[0] in str(info.value)


def test_cancelled_recurrence_still_raises() -> None:
    event = vevent(START, END, SUMMARY, "STATUS:CANCELLED", "RRULE:FREQ=WEEKLY")
    with pytest.raises(SourceChanged, match="RRULE"):
        parse_kusss_ics(ics(event))


@pytest.mark.parametrize("extra", [(), ("STATUS:CANCELLED",)])
def test_duplicate_uid_raises(extra: tuple[str, ...]) -> None:
    other_start = "DTSTART;TZID=Europe/Vienna:20301112T101500"
    other_end = "DTEND;TZID=Europe/Vienna:20301112T114500"
    first = vevent(START, END, SUMMARY, *extra, uid="twice")
    second = vevent(other_start, other_end, SUMMARY, uid="twice")
    with pytest.raises(SourceChanged, match=r"'twice'.*more than once"):
        parse_kusss_ics(ics(first, second))


@pytest.mark.parametrize("lines", [(), ("UID:",)])
def test_missing_uid_raises(lines: tuple[str, ...]) -> None:
    with pytest.raises(SourceChanged, match="no UID"):
        parse_kusss_ics(ics(vevent(*lines, START, END, SUMMARY, uid=None)))


@pytest.mark.parametrize("text", ["", "   ", "\r\n\r\n", "\ufeff"])
def test_empty_text_raises(text: str) -> None:
    with pytest.raises(SourceChanged, match="empty response"):
        parse_kusss_ics(text)


@pytest.mark.parametrize(
    "text",
    [
        "<!DOCTYPE html><html><body>Anmeldung</body></html>",
        "Not Found",
        '{"error": "x"}',
        "BEGIN:VEVENT\r\nUID:1\r\nEND:VEVENT\r\n",
        "BEGIN:VTODO\r\nUID:1\r\nEND:VTODO\r\n",
        ics() + ics(),
        ics() + "<html>",
        "END:VCALENDAR",
    ],
)
def test_not_a_calendar_raises(text: str) -> None:
    with pytest.raises(SourceChanged):
        parse_kusss_ics(text)


def test_truncated_download_raises_at_every_line() -> None:
    """A cut-off feed must never look like a feed with fewer events (= mass cancellation)."""
    lines = fixture_text().splitlines()
    for count in range(1, len(lines)):
        with pytest.raises(SourceChanged):
            parse_kusss_ics("\r\n".join(lines[:count]))


@pytest.mark.parametrize("tzid", [("TZID:A", "TZID:B"), ("TZID:Europe",)])
def test_damaged_timezone_block_raises_cleanly(tzid: tuple[str, ...]) -> None:
    timezone = ("BEGIN:VTIMEZONE", *tzid, "END:VTIMEZONE")
    event = vevent("DTSTART;TZID=Europe:20300701T080000", "DTEND:20300701T093000Z", SUMMARY)
    with pytest.raises(SourceChanged):
        parse_kusss_ics(ics(event, timezone=timezone))


def test_errors_contain_no_calendar_contents() -> None:
    text = fixture_text()
    for broken in (text + "Geheimnis", text.replace("END:VCALENDAR", ""), "Geheimnis" + text):
        with pytest.raises(SourceChanged) as info:
            parse_kusss_ics(broken)
        assert "Geheimnis" not in str(info.value)
        assert "Drachen" not in str(info.value)
        assert info.value.__cause__ is None  # nor in the traceback (icalendar quotes input)
        assert info.value.__suppress_context__


# --- STATUS, unknown properties, empty calendar ----------------------------------------------


@pytest.mark.parametrize("status", ["CANCELLED", "cancelled", " Cancelled "])
def test_cancelled_events_are_left_out(status: str) -> None:
    kept = vevent(START, END, SUMMARY, uid="kept")
    cancelled = vevent(START, END, SUMMARY, f"STATUS:{status}", uid="cancelled")
    items = parse_kusss_ics(ics(cancelled, kept))
    assert [i.source_id for i in items] == ["kept"]


@pytest.mark.parametrize("status", ["CONFIRMED", "TENTATIVE", "", "ANYTHING"])
def test_other_statuses_are_kept(status: str) -> None:
    assert parse_one(START, END, SUMMARY, f"STATUS:{status}").title == "Drachenkunde"


def test_unknown_properties_and_components_are_ignored() -> None:
    event = vevent(
        START,
        END,
        SUMMARY,
        "X-GWSHOW-AS:BUSY",
        "X-NEU;FOO=BAR:1",
        "SEQUENCE:3",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-PT15M",
        "DESCRIPTION:Wecker",
        "END:VALARM",
    )
    (item,) = parse_kusss_ics(ics(event))
    assert item == parse_one(START, END, SUMMARY)


def test_calendar_without_events() -> None:
    assert parse_kusss_ics(ics()) == []


# --- feed_window ---------------------------------------------------------------------------


def test_feed_window_of_nothing() -> None:
    assert feed_window([]) is None
    assert feed_window(iter(())) is None


def test_feed_window_spans_all_items_in_any_order() -> None:
    items = parse_kusss_ics(fixture_text())
    expected = (utc(2030, 3, 29, 9, 15), utc(2031, 2, 1, 12, 0))
    assert feed_window(items) == expected
    assert feed_window(reversed(items)) == expected


def test_feed_window_uses_the_latest_end_not_the_end_of_the_last_start() -> None:
    long_event = vevent("DTSTART:20300701T080000Z", "DTEND:20300705T080000Z", SUMMARY, uid="a")
    short_event = vevent("DTSTART:20300702T080000Z", "DTEND:20300702T090000Z", SUMMARY, uid="b")
    items = parse_kusss_ics(ics(long_event, short_event))
    assert feed_window(items) == (utc(2030, 7, 1, 8), utc(2030, 7, 5, 8))


def test_feed_window_compares_instants_not_wall_clocks() -> None:
    """In the repeated hour 02:30 can be later than 02:45."""

    def item(uid: str, at: datetime) -> EventItem:
        return EventItem("s", uid, uid, "course", "t", start=at, end=at)

    early = item("early", datetime(2030, 10, 27, 2, 45, tzinfo=VIENNA, fold=0))
    late = item("late", datetime(2030, 10, 27, 2, 30, tzinfo=VIENNA, fold=1))
    window = feed_window([late, early])
    assert window is not None
    assert [w.astimezone(UTC) for w in window] == [
        utc(2030, 10, 27, 0, 45),
        utc(2030, 10, 27, 1, 30),
    ]

"""The merged calendar feed (backend/core/calfeed.py). Invented data only."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from icalendar import Calendar

from backend.core.calfeed import build_feed
from backend.core.models import CourseEvent, Deadline, Exam

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)
H = timedelta(hours=1)


def tracked(source_id: str) -> dict[str, Any]:
    return {
        "source": "test",
        "source_id": source_id,
        "first_seen_at": NOW - timedelta(days=60),
        "updated_at": NOW - timedelta(days=1),
        "content_hash": "x",
    }


def klass(source_id: str, start: datetime, **kw: Any) -> CourseEvent:
    values: dict[str, Any] = {
        "uid": f"uid-{source_id}",
        "kind": "class",
        "title": "Drachenkunde 1",
        "start": start,
        "end": start + 90 * timedelta(minutes=1),
        "lva_nr": "123.456",
        "term": "2030W",
        "lecturer": "Erika Muster",
        "course_type": "VL",
        "location": "HS 1",
    }
    return CourseEvent(**(tracked(source_id) | values | kw))


def deadline(source_id: str, due: datetime, **kw: Any) -> Deadline:
    values: dict[str, Any] = {
        "title": "Abgabe Drachenfutter",
        "module": "assign",
        "due": due,
        "course_name": "Drachenkunde 1",
        "url": "https://moodle.jku.at/mod/assign/view.php?id=1",
        "moodle_open": True,
    }
    return Deadline(**(tracked(source_id) | values | kw))


def exam(source_id: str, start: datetime, **kw: Any) -> Exam:
    values: dict[str, Any] = {
        "title": "Drachenkunde 1",
        "start": start,
        "end": start + 2 * H,
        "lva_nr": "123.456",
        "course_type": "VL",
        "location": "HS 2",
        "registration_state": "SIGNON",
    }
    return Exam(**(tracked(source_id) | values | kw))


def parse(
    events: list[CourseEvent] | None = None,
    exams: list[Exam] | None = None,
    deadlines: list[Deadline] | None = None,
    terms: list[dict[str, Any]] | None = None,
) -> list[Any]:
    raw = build_feed(events or [], exams or [], deadlines or [], terms, NOW)
    return list(Calendar.from_ical(raw).walk("VEVENT"))


def summaries(found: list[Any]) -> list[str]:
    return [str(e["SUMMARY"]) for e in found]


def test_calendar_header() -> None:
    cal = Calendar.from_ical(build_feed([], [], [], None, NOW))
    assert str(cal["VERSION"]) == "2.0"
    assert str(cal["X-WR-CALNAME"]) == "JKU Hub"
    assert "PRODID" in cal


def test_class_is_written_in_utc_with_details() -> None:
    [ev] = parse([klass("a", NOW + 2 * H)])
    assert str(ev["SUMMARY"]) == "Drachenkunde 1 (VL)"
    assert ev.decoded("DTSTART") == NOW + 2 * H
    assert ev.decoded("DTSTART").utcoffset() == timedelta(0)
    assert ev.decoded("DTEND") == NOW + 2 * H + timedelta(minutes=90)
    assert str(ev["LOCATION"]) == "HS 1"
    assert "123.456" in str(ev["DESCRIPTION"]) and "Erika Muster" in str(ev["DESCRIPTION"])
    assert str(ev["STATUS"]) == "CONFIRMED"


def test_uids_are_stable_unique_and_do_not_repeat_source_ids() -> None:
    one, two = "at-jku-kusss-coursedate-111", "at-jku-kusss-coursedate-222"
    first = [str(e["UID"]) for e in parse([klass(one, NOW + H), klass(two, NOW + 2 * H)])]
    moved = parse([klass(one, NOW + 5 * H), klass(two, NOW + 2 * H)])
    assert first == [str(e["UID"]) for e in moved]  # a moved class keeps its UID
    assert len(set(first)) == 2
    assert not any("kusss" in u or "111" in u for u in first)
    assert all(u.endswith("@jku-hub") for u in first)


def test_recently_removed_class_is_cancelled_old_removal_left_out() -> None:
    recent = klass("a", NOW + 24 * H, removed_at=NOW - timedelta(days=2))
    old = klass("b", NOW + 48 * H, removed_at=NOW - timedelta(days=8))
    [ev] = parse([recent, old])
    assert str(ev["STATUS"]) == "CANCELLED"
    assert str(ev["SUMMARY"]).startswith("Cancelled: ")


def test_old_classes_are_left_out() -> None:
    found = parse(
        [klass("old", NOW - timedelta(days=31)), klass("recent", NOW - timedelta(days=29))]
    )
    assert len(found) == 1


def test_only_registered_exams() -> None:
    found = parse(
        exams=[
            exam("mine", NOW + 72 * H),
            exam("other", NOW + 96 * H, registration_state=None),
            exam("strange", NOW + 96 * H, registration_state="SOMETHING_NEW"),
        ]
    )
    assert summaries(found) == ["Exam: Drachenkunde 1 (VL)"]
    assert str(found[0]["LOCATION"]) == "HS 2"


def test_removed_registered_exam_is_cancelled() -> None:
    [ev] = parse(exams=[exam("x", NOW + 72 * H, removed_at=NOW - H)])
    assert str(ev["STATUS"]) == "CANCELLED"


def test_only_open_deadlines() -> None:
    found = parse(
        deadlines=[
            deadline("open", NOW + 24 * H),
            deadline("done", NOW + 24 * H, done=True),
            deadline("hidden", NOW + 24 * H, hidden=True),
            deadline("closed", NOW + 24 * H, moodle_open=False),
            deadline("removed", NOW + 24 * H, removed_at=NOW - H),
            deadline("plain", NOW + 24 * H, moodle_open=None, title="Kalendereintrag"),
        ]
    )
    assert sorted(summaries(found)) == ["Abgabe Drachenfutter", "Kalendereintrag"]
    ev = next(e for e in found if str(e["SUMMARY"]) == "Abgabe Drachenfutter")
    assert ev.decoded("DTSTART") == ev.decoded("DTEND") == NOW + 24 * H
    assert str(ev["URL"]).startswith("https://moodle.jku.at/")
    assert str(ev["TRANSP"]) == "TRANSPARENT"


def test_deadline_url_must_be_https() -> None:
    [ev] = parse(deadlines=[deadline("x", NOW + H, url="javascript:alert(1)")])
    assert "URL" not in ev


def test_meetings_have_their_end_and_only_while_open() -> None:
    found = parse(
        deadlines=[
            deadline("m", NOW + H, module="meeting", ends_at=NOW + 2 * H, title="Zoom"),
            deadline("gone", NOW + H, module="meeting", moodle_open=False, title="Zoom alt"),
        ]
    )
    [ev] = found
    assert ev.decoded("DTEND") == NOW + 2 * H
    assert "TRANSP" not in ev or str(ev["TRANSP"]) != "TRANSPARENT"


def test_registration_periods_are_all_day_and_end_inclusive() -> None:
    terms = [
        {
            "term": "2031S",
            "periods": [
                {"kind": "mainRegistration", "start": "2031-02-01", "end": "2031-02-28"},
                {"kind": "semester", "start": "2031-03-01", "end": "2031-09-30"},
            ],
        },
        {
            "term": "2030S",
            "periods": [{"kind": "mainRegistration", "start": "2030-02-01", "end": "2030-02-28"}],
        },
    ]
    [ev] = parse(terms=terms)
    assert str(ev["SUMMARY"]) == "LVA-Anmeldung 2031S"
    assert ev.decoded("DTSTART") == date(2031, 2, 1)
    assert ev.decoded("DTEND") == date(2031, 3, 1)  # exclusive: 28 Feb is included


def test_titles_cannot_inject_calendar_lines() -> None:
    evil = "Drachen\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:injected"
    found = parse([klass("a", NOW + H, title=evil, location="HS 1\nORGANIZER:x")])
    assert len(found) == 1
    assert "SUMMARY:injected" in str(found[0]["SUMMARY"])  # kept as text, not as a property
    assert "ORGANIZER" not in found[0]

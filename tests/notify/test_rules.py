"""Notification rules (docs/notifications.md): triggers, keys, priorities, privacy, Vienna time."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from backend.core.models import Change, ConnectorState, CourseEvent, Deadline, Exam
from backend.notify.rules import DASH, Message, Snapshot, day_time, due_messages

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # Mon 7 Oct 2030, 10:00 in Vienna (CEST)
TERMS_2030W = [
    {
        "term": "2031S",
        "periods": [
            {"kind": "semester", "start": "2031-03-01", "end": "2031-09-30"},
            {"kind": "mainRegistration", "start": "2030-10-07", "end": "2030-10-08"},
        ],
    }
]


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def change(
    id: int,
    item_type: str,
    kind: str,
    *,
    title: str = "Algorithmen und Datenstrukturen",
    item_id: int = 1,
    old: dict[str, Any] | None = None,
    new: dict[str, Any] | None = None,
    detected_at: datetime = NOW,
) -> Change:
    return Change(
        id=id,
        kind=kind,
        item_type=item_type,
        item_id=item_id,
        title=title,
        detected_at=detected_at,
        old=old,
        new=new,
    )


def deadline(id: int = 1, hours: float = 24, **values: Any) -> Deadline:
    fields: dict[str, Any] = {
        "title": "Abgabe Übung 3",
        "module": "assign",
        "course_name": "Algorithmen und Datenstrukturen",
        "lva_nrs": ["123.456"],
        "url": f"https://moodle.jku.at/jku/mod/assign/view.php?id={4700 + id}",
        "moodle_open": True,
        **values,
    }
    return Deadline(
        id=id,
        source="moodle",
        source_id=str(id),
        first_seen_at=NOW,
        updated_at=NOW,
        content_hash="",
        due=NOW + timedelta(hours=hours),
        **fields,
    )


def exam(id: int = 1, **values: Any) -> Exam:
    fields: dict[str, Any] = {
        "title": "Klausur Algorithmen",
        "start": NOW + timedelta(days=30),
        "lva_nr": "123.456",
        "term": "2030W",
        "location": "HS 1",
        **values,
    }
    return Exam(
        id=id,
        source="myjku",
        source_id=str(id),
        first_seen_at=NOW,
        updated_at=NOW,
        content_hash="",
        **fields,
    )


def event(id: int = 1, hours: float = 24, **values: Any) -> CourseEvent:
    fields: dict[str, Any] = {
        "uid": f"u{id}",
        "kind": "lecture",
        "title": "Algorithmen und Datenstrukturen",
        "lva_nr": "123.456",
        "lecturer": "Erika Mustermann",
        "location": "HS 1",
        **values,
    }
    start = NOW + timedelta(hours=hours)
    return CourseEvent(
        id=id,
        source="kusss-ical",
        source_id=str(id),
        first_seen_at=NOW,
        updated_at=NOW,
        content_hash="",
        start=start,
        end=start + timedelta(minutes=90),
        **fields,
    )


def due(snapshot: Snapshot, *, now: datetime = NOW, details: bool = False) -> list[Message]:
    return due_messages(snapshot, now, details=details)


def one(snapshot: Snapshot, *, now: datetime = NOW, details: bool = False) -> Message:
    found = due(snapshot, now=now, details=details)
    assert len(found) == 1, found
    return found[0]


# -- changes ----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["added", "updated"])
def test_grade_added_or_updated_is_high(kind: str) -> None:
    snap = Snapshot(changes=[change(7, "grade", kind, new={"grade": "gut (2)"})])
    off = one(snap)
    assert (off.key, off.title, off.priority) == ("change:7", "New grade", "high")
    assert "gut" not in off.body and "Algorithmen" not in off.body
    on = one(snap, details=True)
    assert on.key == "change:7"
    assert on.body == f"Algorithmen und Datenstrukturen {DASH} gut (2)"


def test_cancelled_class_only_while_its_start_is_in_the_future() -> None:
    future = change(3, "event", "removed", old={"start": iso(NOW + timedelta(days=1, hours=1))})
    past = change(4, "event", "removed", old={"start": iso(NOW - timedelta(minutes=1))})
    exactly_now = change(5, "event", "removed", old={"start": iso(NOW)})
    message = one(Snapshot(changes=[future, past, exactly_now]), details=True)
    assert (message.key, message.title, message.priority) == (
        "change:3",
        "Class cancelled or removed",
        "high",
    )
    assert message.body == "Algorithmen und Datenstrukturen, Tue 8 Oct, 11:00"


def test_class_moved_and_room_changed_are_low() -> None:
    moved = change(
        1,
        "event",
        "moved",
        old={"start": iso(NOW + timedelta(days=1)), "end": iso(NOW + timedelta(days=1, hours=1))},
        new={"start": iso(NOW + timedelta(days=2)), "end": iso(NOW + timedelta(days=2, hours=1))},
    )
    room = change(
        2, "event", "room_changed", item_id=9, old={"location": "HS 1"}, new={"location": "S3 055"}
    )
    snap = Snapshot(changes=[moved, room], events=[event(9, hours=24)])
    off = {m.key: m for m in due(snap)}
    assert (off["change:1"].title, off["change:1"].priority) == ("Class moved", "low")
    assert (off["change:2"].title, off["change:2"].priority) == ("Room changed", "low")
    on = {m.key: m for m in due(snap, details=True)}
    assert on["change:1"].body == (
        "Algorithmen und Datenstrukturen, now Wed 9 Oct, 10:00, was Tue 8 Oct, 10:00"
    )
    assert on["change:2"].body == "Algorithmen und Datenstrukturen, now in S3 055, Tue 8 Oct, 10:00"


def test_exam_changes() -> None:
    start = iso(NOW + timedelta(days=20))
    snap = Snapshot(
        changes=[
            change(1, "exam", "added", new={"start": start, "location": "HS 1"}),
            change(2, "exam", "moved", old={"start": start}, new={"start": iso(NOW)}),
            change(3, "exam", "room_changed", old={"location": "HS 1"}, new={"location": "HS 2"}),
            change(4, "exam", "removed", old={"start": start, "location": "HS 1"}),
            change(5, "exam", "updated", new={"registration_state": "SIGNON"}),
            change(6, "exam", "restored", new={"start": start}),
        ],
        exams=[exam(1)],
    )
    found = {m.key: m for m in due(snap)}
    assert {k: (m.title, m.priority) for k, m in found.items()} == {
        "change:1": ("New exam date", "low"),
        "change:2": ("Exam moved", "low"),
        "change:3": ("Exam room changed", "low"),
        "change:4": ("Exam cancelled or removed", "high"),
    }
    on = {m.key: m for m in due(snap, details=True)}
    assert on["change:1"].body == "Algorithmen und Datenstrukturen, Sun 27 Oct, 09:00, HS 1"
    assert on["change:3"].body == "Algorithmen und Datenstrukturen, now in HS 2, Wed 6 Nov, 09:00"


def test_new_deadline_links_to_moodle() -> None:
    snap = Snapshot(
        changes=[
            change(1, "deadline", "added", item_id=5, new={"due": iso(NOW + timedelta(days=9))})
        ],
        deadlines=[deadline(5, hours=24 * 9)],
    )
    message = one(snap)
    assert (message.title, message.priority) == ("New deadline", "low")
    assert message.click == "https://moodle.jku.at/jku/mod/assign/view.php?id=4705"
    on = one(snap, details=True)
    assert on.body == "Algorithmen und Datenstrukturen, due Wed 16 Oct, 10:00"


def test_unsafe_links_are_left_out() -> None:
    for url in ("javascript:alert(1)", "http://moodle.jku.at/x", "https://a b", "https://ü.at/"):
        snap = Snapshot(
            changes=[change(1, "deadline", "added", item_id=5, new={"due": iso(NOW)})],
            deadlines=[deadline(5, hours=3, url=url)],
        )
        assert [m.click for m in due(snap)] == [None, None]  # the change and the reminder


def test_new_moodle_material() -> None:
    snap = Snapshot(changes=[change(1, "activity", "added", title="Folien Kapitel 4")])
    message = one(snap)
    assert (message.title, message.priority) == ("New material in Moodle", "low")
    assert "Folien" not in message.body
    assert one(snap, details=True).body == "Folien Kapitel 4"


@pytest.mark.parametrize(
    ("item_type", "kind"),
    [
        ("event", "added"),
        ("event", "restored"),
        ("deadline", "moved"),
        ("deadline", "removed"),
        ("deadline", "restored"),
        ("grade", "removed"),
        ("grade", "restored"),
        ("activity", "removed"),
        ("activity", "restored"),
    ],
)
def test_other_changes_are_not_announced(item_type: str, kind: str) -> None:
    old = {"start": iso(NOW + timedelta(days=1)), "due": iso(NOW + timedelta(days=1))}
    assert due(Snapshot(changes=[change(1, item_type, kind, old=old, new=old)])) == []


# -- deadline reminders -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("left", "expected"),
    [
        (timedelta(hours=48, seconds=1), None),
        (timedelta(hours=48), "due48"),
        (timedelta(hours=6, seconds=1), "due48"),
        (timedelta(hours=6), "due6"),
        (timedelta(seconds=1), "due6"),
        (timedelta(0), None),
        (timedelta(hours=-1), None),
    ],
)
def test_deadline_reminder_windows(left: timedelta, expected: str | None) -> None:
    snap = Snapshot(deadlines=[deadline(3, hours=left.total_seconds() / 3600)])
    found = due(snap)
    if expected is None:
        assert found == []
        return
    message = found[0]
    assert message.key == f"{expected}:3:{iso(NOW + left)}"
    assert message.priority == "default"
    assert message.title == ("Deadline in 6 hours" if expected == "due6" else "Deadline in 2 days")
    assert message.click == "https://moodle.jku.at/jku/mod/assign/view.php?id=4703"


@pytest.mark.parametrize(
    "values",
    [
        {"done": True},
        {"hidden": True},
        {"removed_at": NOW},
        {"module": "meeting"},
        {"moodle_open": False},
    ],
)
def test_only_open_deadlines_remind(values: dict[str, Any]) -> None:
    assert due(Snapshot(deadlines=[deadline(1, hours=5, **values)])) == []


def test_deadline_never_seen_in_the_timeline_still_reminds() -> None:
    assert len(due(Snapshot(deadlines=[deadline(1, hours=5, moodle_open=None)]))) == 1


def test_moved_deadline_gets_a_new_key() -> None:
    first = one(Snapshot(deadlines=[deadline(1, hours=30)]))
    later = one(Snapshot(deadlines=[deadline(1, hours=40)]))
    assert first.key != later.key
    assert first.key.startswith("due48:1:") and later.key.startswith("due48:1:")


def test_reminder_details() -> None:
    message = one(Snapshot(deadlines=[deadline(1, hours=5)]), details=True)
    assert message.body == "Abgabe Übung 3, due Mon 7 Oct, 15:00"


# -- exam reminders ---------------------------------------------------------------------------


def test_exam_registration_open() -> None:
    begin, end = NOW - timedelta(hours=1), NOW + timedelta(days=5)
    message = one(Snapshot(exams=[exam(4, registration_begin=begin, registration_end=end)]))
    assert message.key == f"regopen:4:{iso(begin)}"
    assert (message.title, message.priority) == ("Exam registration open", "default")


@pytest.mark.parametrize(
    ("begin", "end"),
    [
        (NOW + timedelta(minutes=1), NOW + timedelta(days=5)),  # not open yet
        (NOW - timedelta(days=5), NOW),  # closed exactly now
        (None, NOW + timedelta(days=5)),  # unknown begin
    ],
)
def test_exam_registration_not_open(begin: datetime | None, end: datetime) -> None:
    snap = Snapshot(exams=[exam(4, registration_begin=begin, registration_end=end)])
    assert [m.key for m in due(snap) if m.key.startswith("regopen")] == []


def test_exam_registration_closes_soon() -> None:
    begin, end = NOW - timedelta(days=5), NOW + timedelta(hours=24)
    found = {
        m.key: m
        for m in due(Snapshot(exams=[exam(4, registration_begin=begin, registration_end=end)]))
    }
    assert set(found) == {f"regopen:4:{iso(begin)}", f"regclose:4:{iso(end)}"}
    closing = found[f"regclose:4:{iso(end)}"]
    assert (closing.title, closing.priority) == ("Exam registration closes soon", "default")
    later = exam(4, registration_begin=begin, registration_end=NOW + timedelta(hours=24, seconds=1))
    assert [m.key for m in due(Snapshot(exams=[later])) if m.key.startswith("regclose")] == []


def test_unregister_deadline_only_for_registered_exams() -> None:
    deadline_at = NOW + timedelta(hours=20)
    registered = exam(4, registration_state="SIGNON", unregister_deadline=deadline_at)
    message = one(Snapshot(exams=[registered]))
    assert message.key == f"unreg:4:{iso(deadline_at)}"
    assert (message.title, message.priority) == ("Last day to unregister from an exam", "default")
    assert due(Snapshot(exams=[exam(4, unregister_deadline=deadline_at)])) == []
    too_early = exam(4, registration_state="SIGNON", unregister_deadline=NOW + timedelta(hours=25))
    assert due(Snapshot(exams=[too_early])) == []
    passed = exam(4, registration_state="SIGNON", unregister_deadline=NOW)
    assert due(Snapshot(exams=[passed])) == []


def test_removed_exams_do_not_remind() -> None:
    gone = exam(
        4,
        removed_at=NOW,
        registration_state="SIGNON",
        registration_begin=NOW - timedelta(days=1),
        registration_end=NOW + timedelta(hours=1),
        unregister_deadline=NOW + timedelta(hours=1),
    )
    assert due(Snapshot(exams=[gone])) == []


# -- course registration periods --------------------------------------------------------------


def test_course_registration_opens_today_and_ends_tomorrow() -> None:
    found = {m.key: m for m in due(Snapshot(terms=TERMS_2030W))}
    assert {k: (m.title, m.priority) for k, m in found.items()} == {
        "term:2031S:mainRegistration:start": ("Course registration opens today", "default"),
        "term:2031S:mainRegistration:end": ("Course registration ends tomorrow", "default"),
    }
    assert due(Snapshot(terms=TERMS_2030W), now=NOW + timedelta(days=2)) == []


def test_course_registration_uses_the_vienna_date_across_dst() -> None:
    # 2030-10-26 22:30 UTC is already Sunday 27 Oct, 00:30 in Vienna (still CEST, UTC+2)
    late = datetime(2030, 10, 26, 22, 30, tzinfo=UTC)
    terms = [
        {
            "term": "2031S",
            "periods": [{"kind": "mainRegistration", "start": "2030-10-27", "end": "2030-10-28"}],
        }
    ]
    assert {m.key for m in due(Snapshot(terms=terms), now=late)} == {
        "term:2031S:mainRegistration:start",
        "term:2031S:mainRegistration:end",
    }
    # one hour earlier it is still Saturday in Vienna
    assert due(Snapshot(terms=terms), now=late - timedelta(hours=1)) == []
    # winter time (UTC+1): 23:30 UTC on 28 Feb is 1 March, 00:30
    winter = datetime(2031, 2, 28, 23, 30, tzinfo=UTC)
    terms = [
        {
            "term": "2031S",
            "periods": [{"kind": "mainRegistration", "start": "2031-03-01", "end": "2031-03-31"}],
        }
    ]
    assert [m.key for m in due(Snapshot(terms=terms), now=winter)] == [
        "term:2031S:mainRegistration:start"
    ]


@pytest.mark.parametrize(
    "terms",
    [
        None,
        "nonsense",
        [None, 3, {"term": None}],
        [{"term": "2031S", "periods": None}],
        [{"term": "2031S", "periods": [{"kind": "mainRegistration", "start": "soon", "end": 5}]}],
        [{"term": "x:y", "periods": [{"kind": "mainRegistration", "start": "2030-10-07"}]}],
        [{"term": "2031S", "periods": [{"kind": "courses", "start": "2030-10-07"}]}],
    ],
)
def test_malformed_or_other_periods_are_ignored(terms: Any) -> None:
    assert due(Snapshot(terms=terms)) == []


# -- JKU login --------------------------------------------------------------------------------


def state(**values: Any) -> ConnectorState:
    fields: dict[str, Any] = {
        "name": "kusss-ical",
        "health": "auth_required",
        "last_error": "session expired: kusss-ical token=abc",
        "last_error_at": NOW - timedelta(minutes=5),
        "last_success_at": NOW - timedelta(days=1),
        **values,
    }
    return ConnectorState(**fields)


def test_login_needed_once_per_expiry() -> None:
    message = one(Snapshot(connectors=[state()]), details=True)
    assert message.key == f"auth:kusss-ical:{iso(NOW - timedelta(minutes=5))}"
    assert (message.title, message.priority) == ("JKU login needed", "default")
    # always without details: not even the connector name
    assert "kusss" not in message.title + message.body
    # told after the last success: quiet, even though last_error_at moves with every failed sync
    told = {"kusss-ical": NOW - timedelta(hours=1)}
    assert due(Snapshot(connectors=[state()], auth_sent=told)) == []
    # never succeeded, already told: quiet
    assert due(Snapshot(connectors=[state(last_success_at=None)], auth_sent=told)) == []
    # told about an earlier expiry, then it worked again: this is a new expiry
    old = {"kusss-ical": NOW - timedelta(days=2)}
    assert len(due(Snapshot(connectors=[state()], auth_sent=old))) == 1
    # healthy or broken connectors: nothing
    assert due(Snapshot(connectors=[state(health="ok"), state(name="x", health="broken")])) == []
    assert one(Snapshot(connectors=[state(last_error_at=None)])).key == "auth:kusss-ical:unknown"


# -- privacy ----------------------------------------------------------------------------------

SECRET_TITLE = "Zauberkunde für Fortgeschrittene"
SECRET_GRADE = "befriedigend (3)"
SECRET_ROOM = "Zauberturm 7"
SECRET_PERSON = "Minerva McGonagall"
SECRET_LVA = "987.654"
SECRET_ACTIVITY = "Folien Drachenkunde"
SECRET_DEADLINE = "Abgabe Drachenei"
SECRET_EXAM = "Klausur Verwandlung"
SECRET_COURSE = "Moodle Kurs Zaubertränke"
SECRET_CONNECTOR = "moodle-geheim"
SECRETS = (
    SECRET_TITLE,
    SECRET_GRADE,
    SECRET_ROOM,
    SECRET_PERSON,
    SECRET_LVA,
    SECRET_ACTIVITY,
    SECRET_DEADLINE,
    SECRET_EXAM,
    SECRET_COURSE,
    SECRET_CONNECTOR,
)


def everything() -> Snapshot:
    """A snapshot that triggers every rule, full of names that must not leak without details."""
    soon = iso(NOW + timedelta(days=1))
    later = iso(NOW + timedelta(days=2))
    named = SECRET_TITLE
    secret_exam = {
        "title": SECRET_EXAM,
        "lva_nr": SECRET_LVA,
        "location": SECRET_ROOM,
        "registration_begin": NOW - timedelta(days=1),
        "registration_end": NOW + timedelta(hours=3),
    }
    secret_deadline = {
        "title": SECRET_DEADLINE,
        "course_name": SECRET_COURSE,
        "lva_nrs": [SECRET_LVA],
    }
    return Snapshot(
        changes=[
            change(1, "grade", "added", title=named, new={"grade": SECRET_GRADE, "ects": 6}),
            change(2, "grade", "updated", title=named, new={"grade": SECRET_GRADE}),
            change(
                3, "event", "removed", title=named, old={"start": soon, "location": SECRET_ROOM}
            ),
            change(4, "event", "moved", title=named, old={"start": soon}, new={"start": later}),
            change(5, "event", "room_changed", title=named, new={"location": SECRET_ROOM}),
            change(6, "exam", "added", title=named, new={"start": soon, "location": SECRET_ROOM}),
            change(7, "exam", "moved", title=named, old={"start": soon}, new={"start": later}),
            change(8, "exam", "room_changed", title=named, new={"location": SECRET_ROOM}),
            change(9, "exam", "removed", title=named, old={"start": soon, "location": SECRET_ROOM}),
            change(10, "deadline", "added", title=SECRET_DEADLINE, new={"due": soon}),
            change(11, "activity", "added", title=SECRET_ACTIVITY, new={"module": "resource"}),
        ],
        deadlines=[
            deadline(1, hours=30, **secret_deadline),
            deadline(2, hours=3, **secret_deadline),
        ],
        exams=[
            exam(1, **secret_exam),
            exam(
                2,
                **{**secret_exam, "registration_end": NOW + timedelta(days=9)},
                registration_state="SIGNON",
                unregister_deadline=NOW + timedelta(hours=2),
            ),
        ],
        events=[
            event(
                1,
                title=SECRET_TITLE,
                lecturer=SECRET_PERSON,
                lva_nr=SECRET_LVA,
                location=SECRET_ROOM,
            )
        ],
        connectors=[state(name=SECRET_CONNECTOR)],
        terms=TERMS_2030W,
    )


def test_every_rule_fires_in_the_privacy_scenario() -> None:
    kinds = {m.key.split(":")[0] for m in due(everything())}
    assert kinds == {"change", "due48", "due6", "regopen", "regclose", "unreg", "term", "auth"}
    assert len([m for m in due(everything()) if m.key.startswith("change:")]) == 11


def test_without_details_nothing_names_a_course_grade_room_person_or_number() -> None:
    messages = due(everything(), details=False)
    assert len(messages) >= 18
    for message in messages:
        text = f"{message.title}\n{message.body}".casefold()
        for secret in SECRETS:
            assert secret.casefold() not in text, (message.key, secret)
        for word in ("zauber", "drachen", "verwandlung", "987", "654", "geheim"):
            assert word not in text, (message.key, word)
        assert message.body, message.key  # ntfy shows "triggered" for an empty body
    for message in messages:
        if message.click is not None:
            assert message.click.startswith("https://moodle.jku.at/")


def test_with_details_the_names_are_there() -> None:
    text = "\n".join(f"{m.title}\n{m.body}" for m in due(everything(), details=True))
    for secret in (SECRET_TITLE, SECRET_GRADE, SECRET_ROOM, SECRET_DEADLINE, SECRET_EXAM):
        assert secret in text
    assert SECRET_ACTIVITY in text
    assert SECRET_CONNECTOR not in text  # login messages never carry details


# -- formatting and contract ------------------------------------------------------------------


def test_day_time_is_vienna_time_across_dst() -> None:
    assert day_time(datetime(2030, 10, 26, 8, 15, tzinfo=UTC)) == "Sat 26 Oct, 10:15"  # CEST
    assert day_time(datetime(2030, 10, 28, 9, 15, tzinfo=UTC)) == "Mon 28 Oct, 10:15"  # CET
    assert day_time(datetime(2031, 3, 29, 9, 15, tzinfo=UTC)) == "Sat 29 Mar, 10:15"  # CET
    assert day_time(datetime(2031, 3, 30, 8, 15, tzinfo=UTC)) == "Sun 30 Mar, 10:15"  # CEST


def test_one_message_per_key() -> None:
    twice = change(1, "grade", "added", new={"grade": "1"})
    snap = Snapshot(changes=[twice, twice], deadlines=[deadline(1, hours=3), deadline(1, hours=3)])
    keys = [m.key for m in due(snap)]
    assert len(keys) == len(set(keys)) == 2


def test_naive_now_is_refused() -> None:
    with pytest.raises(ValueError, match="naive"):
        due_messages(Snapshot(), datetime(2030, 10, 7, 8, 0), details=False)

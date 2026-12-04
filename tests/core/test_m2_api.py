"""Milestone 2 API: courses, exams, news, search, meetings, and the Moodle content connector."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from backend.api import security
from backend.api.app import Runtime, create_app
from backend.auth.session import SessionStore
from backend.connectors.base import (
    ActivityItem,
    CourseItem,
    DeadlineItem,
    EventItem,
    ExamItem,
    Fact,
    GradeItem,
    Health,
    SnapshotScope,
    SyncResult,
)
from backend.connectors.moodle.connector import MoodleContentConnector
from backend.core import search
from backend.core.config import Settings
from backend.core.db import set_state
from backend.core.terms import current_term, term_order
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner, state

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)
KEY = "2030W-123.456"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


def event(
    n: int, hours: float, nr: str = "123.456", title: str = "Übungen zu Beispielen"
) -> EventItem:
    start = NOW + timedelta(hours=hours)
    return EventItem(
        "kusss-ical",
        f"u{n}",
        f"u{n}",
        "course",
        title,
        start,
        start + timedelta(hours=1),
        lva_nr=nr,
        term="2030W",
        lecturer="Erika Muster",
        course_type="UE",
        location="HS 1",
    )


def deadline(n: str, title: str, hours: float, **kw: Any) -> DeadlineItem:
    values: dict[str, Any] = {"term": "2030W", "lva_nrs": ("123.456",), **kw}
    return DeadlineItem("moodle-ajax", n, title, NOW + timedelta(hours=hours), **values)


def grade(n: str, title: str, term: str, nr: str | None, **kw: Any) -> GradeItem:
    values: dict[str, Any] = {
        "numeric": True,
        "positive": True,
        "gpa_relevant": True,
        "gpa_value": 2.0,
        "ects": 3.0,
        "graded_on": date(2030, 7, 1),
        **kw,
    }
    return GradeItem("myjku", n, title, "gut", "2", lva_nr=nr, term=term, **values)


MOODLE = CourseItem(
    "moodle-ajax",
    "7",
    "Moodle name",
    lva_nrs=("123.455", "123.456"),
    term="2030W",
    url="https://moodle.jku.at/course/view.php?id=7",
    moodle_course_id=7,
)
MYJKU = CourseItem(
    "myjku",
    KEY,
    "Beispiele",
    lva_nrs=("123.456",),
    term="2030W",
    course_type="UE",
    ects=1.5,
    lecturers=("Erika Muster", "Max Muster"),
    hours_per_week=1.0,
)
ACTIVITIES = [
    ActivityItem(
        "moodle-content",
        "1",
        7,
        "Skript.pdf",
        "resource",
        "Woche 1",
        1,
        "https://moodle.jku.at/mod/resource/view.php?id=1",
    ),
    ActivityItem("moodle-content", "2", 7, "Hinweistext", "label", "Woche 1", 2),
    ActivityItem("moodle-content", "3", 7, "Abgabe A", "assign", "Woche 2", 3),
]


def first() -> SyncResult:
    return SyncResult(
        items=[
            event(1, 5),
            event(2, 29),
            event(3, 5, nr="999.001", title="Andere Lehrveranstaltung"),
            MOODLE,
            MYJKU,
            *ACTIVITIES,
            deadline("1", "Abgabe A", 10),
            deadline("2", "Fremde Gruppe", 11, lva_nrs=("123.455",)),
            deadline("3", "Zoom-Termin", 3, module="meeting", end=NOW + timedelta(hours=6)),
            grade("g1", "Vorkurs", "2030S", "111.222"),
            grade(
                "g2",
                "Anerkannt",
                "2029W",
                None,
                recognised=True,
                gpa_relevant=False,
                numeric=False,
                gpa_value=None,
            ),
            ExamItem(
                "myjku",
                "e1",
                "Klausur Beispiele",
                NOW + timedelta(days=20),
                None,
                lva_nr="123.456",
                term="2030W",
                registration_state="SIGNON",
            ),
            ExamItem(
                "myjku",
                "e2",
                "Klausur Zwei",
                NOW + timedelta(days=30),
                None,
                registration_state="SOMETHING",
            ),
            ExamItem("myjku", "e3", "Klausur Drei", NOW + timedelta(days=31), None),
        ],
        snapshots=[SnapshotScope("activity", "moodle-content", moodle_course_id=7)],
        facts=[
            Fact(
                "myjku:terms",
                [
                    {
                        "term": "2030W",
                        "periods": [
                            {
                                "kind": "mainRegistration",
                                "start": "2030-09-01",
                                "end": "2030-10-31",
                            },
                            {"kind": "unknown", "start": "2030-09-01", "end": "2030-12-31"},
                        ],
                    },
                    {
                        "term": "2030S",
                        "periods": [
                            {"kind": "mainRegistration", "start": "2030-02-01", "end": "2030-03-31"}
                        ],
                    },
                ],
            )
        ],
    )


def second() -> SyncResult:
    result = first()
    result.items.append(
        ActivityItem(
            "moodle-content",
            "9",
            7,
            "Neu.pdf",
            "resource",
            "Woche 2",
            4,
            "https://moodle.jku.at/mod/resource/view.php?id=9",
        )
    )
    result.items.append(grade("g9", "Beispiele", "2030W", "123.456", ects=1.5))
    return result


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector([first(), second()]))
    assert r.run("fake") is Health.OK, state(r).last_error
    with Session(r.engine) as s:
        set_state(s, "last_visit_at", datetime.now(UTC).isoformat())
        s.commit()
    assert r.run("fake") is Health.OK
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: NOW)))
    client.post("/api/login", json={"password": PASSWORD})
    return client


@pytest.mark.parametrize("path", ["exams", "courses", f"courses/{KEY}", "news", "search?q=abc"])
def test_m2_needs_a_login(api: TestClient, path: str) -> None:
    api.cookies.clear()
    assert api.get(f"/api/{path}").status_code == 401


def test_courses_are_merged_from_all_sources(api: TestClient) -> None:
    body = api.get("/api/courses").json()
    assert body["terms"] == ["2030W", "2030S"] and body["term"] == "2030W"
    by_key = {c["key"]: c for c in body["courses"]}
    # 123.455 belongs to the same Moodle course but is not the owner's: no page of its own
    assert set(by_key) == {KEY, "2030W-999.001"}
    c = by_key[KEY]
    assert (c["title"], c["ects"], c["lecturers"]) == (
        "Beispiele",
        1.5,
        ["Erika Muster", "Max Muster"],
    )
    assert c["moodle_url"] == MOODLE.url and c["grade"] == "gut"
    assert c["open_deadlines"] == 1 and c["next_event"]["course_key"] == KEY
    assert by_key["2030W-999.001"]["lecturers"] == ["Erika Muster"]
    assert [x["key"] for x in api.get("/api/courses?term=2030S").json()["courses"]] == [
        "2030S-111.222"
    ]
    assert api.get("/api/courses?term=' OR 1=1").status_code == 422


def test_course_page(api: TestClient) -> None:
    c = api.get(f"/api/courses/{KEY}").json()
    assert len(c["events"]) == 2 and [x["title"] for x in c["exams"]] == ["Klausur Beispiele"]
    assert [d["title"] for d in c["deadlines"]] == ["Abgabe A"]
    assert [
        (s["title"], [(a["name"], a["is_new"]) for a in s["activities"]]) for s in c["sections"]
    ] == [
        ("Woche 1", [("Skript.pdf", False)]),
        ("Woche 2", [("Abgabe A", False), ("Neu.pdf", False)]),
    ]
    for bad in ("2030W-000.000", "x", "2030W-123.456.1", "..%2f..%2fetc"):
        assert api.get(f"/api/courses/{bad}").status_code == 404


def test_exam_registration_is_never_guessed(api: TestClient) -> None:
    body = api.get("/api/exams").json()
    assert [(x["title"], x["registered"], x["registration_state"]) for x in body["exams"]] == [
        ("Klausur Beispiele", True, "SIGNON"),
        ("Klausur Zwei", None, "SOMETHING"),
        ("Klausur Drei", False, None),
    ]
    # only known, running or future periods
    assert [(t["term"], t["label"]) for t in body["term_dates"]] == [("2030W", "LVA-Anmeldung")]


def test_news_is_paged_newest_first_with_links(api: TestClient) -> None:
    body = api.get("/api/news").json()
    assert [(c["item_type"], c["title"]) for c in body["changes"]] == [
        ("grade", "Beispiele"),
        ("activity", "Neu.pdf"),
    ]
    assert body["changes"][0]["course_key"] == KEY
    assert body["changes"][1]["url"].endswith("id=9") and body["next_before"] is None
    page = api.get("/api/news?limit=1").json()
    assert len(page["changes"]) == 1 and page["next_before"] == page["changes"][0]["id"]
    rest = api.get(f"/api/news?limit=1&before={page['next_before']}").json()
    assert [c["title"] for c in rest["changes"]] == ["Neu.pdf"] and rest["next_before"] is None
    assert api.get("/api/news?limit=9999").status_code == 422


def test_meetings_are_in_the_timetable_not_in_deadlines(api: TestClient) -> None:
    (meeting,) = [e for e in api.get("/api/today").json()["today"] if e["title"] == "Zoom-Termin"]
    assert meeting["id"] < 0 and meeting["location"] == "Zoom" and meeting["course_key"] == KEY
    assert (meeting["start"], meeting["end"]) == (
        "2030-10-07T13:00:00+02:00",
        "2030-10-07T16:00:00+02:00",
    )
    today = api.get("/api/today").json()["today"]
    assert [e["start"] for e in today] == sorted(e["start"] for e in today)
    assert "Zoom-Termin" not in [d["title"] for d in api.get("/api/deadlines").json()]


# --- search ----------------------------------------------------------------------------------------


def titles(api: TestClient, q: str) -> list[str]:
    reply = api.get("/api/search", params={"q": q})
    assert reply.status_code == 200, q
    return [h["title"] for h in reply.json()]


def test_search_finds_prefixes_umlauts_and_numbers(api: TestClient) -> None:
    assert "Skript.pdf" in titles(api, "skri")
    assert "Übungen zu Beispielen" in titles(api, "ubung")
    assert "Übungen zu Beispielen" in titles(api, "ÜBUNGEN")
    assert "Beispiele" in titles(api, "123.456")
    assert titles(api, "erika max") == ["Beispiele"]  # all words must match
    assert len([t for t in titles(api, "Übungen") if t == "Übungen zu Beispielen"]) == 1
    assert "Hinweistext" not in titles(api, "hinweis")  # text blocks are not searched
    assert "Zoom-Termin" not in titles(api, "zoom")


@pytest.mark.parametrize(
    "q",
    [
        '"',
        "'",
        "* * *",
        "a AND",
        "NEAR(",
        "title:x OR",
        "(((",
        "-",
        "^",
        "x\x00y",
        "'; DROP TABLE grade;--",
        "ab" * 99,
        "",
        "a",
        "_",
        "__",
    ],
)
def test_hostile_search_input_is_harmless(api: TestClient, q: str) -> None:
    titles(api, q)
    assert titles(api, "skript") == ["Skript.pdf"]


def test_search_operators_are_plain_words() -> None:
    assert search.fts_query('a* OR "b"') == '"a"* "OR"* "b"*'
    assert search.fts_query("!!!") is None


# --- Moodle content connector ------------------------------------------------------------------------


class ContentSite:
    def __init__(self, broken: set[int] | None = None) -> None:
        self.broken = broken or set()
        self.asked: list[int] = []
        self.paths: set[str] = set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.add(request.url.path)
        if request.url.path == "/my/":
            page = '{"sesskey":"k1"}<a href="https://moodle.jku.at/login/logout.php?sesskey=k1">'
            return httpx.Response(200, text=page)
        (call,) = json.loads(request.content)
        fixtures = Path(__file__).parents[1] / "fixtures" / "moodle"
        if "courses" in call["methodname"]:
            data = json.loads((fixtures / "ajax_courses.json").read_text(encoding="utf-8"))
            data = data[0]["data"] if isinstance(data, list) else data.get("data", data)
            now = datetime.now(UTC).date()
            rows = [
                {
                    **data["courses"][0],
                    "id": n,
                    "shortname": f"{term}123456",
                    "fullname": f"C{n}",
                    "idnumber": f"{term}123456",
                }
                for n, term in ((7, current_term(now)), (8, current_term(now)), (9, "2001W"))
            ]
            return httpx.Response(200, json=[{"error": False, "data": {**data, "courses": rows}}])
        course = call["args"]["courseid"]
        self.asked.append(course)
        reply = json.loads((fixtures / "ajax_course_state.json").read_text(encoding="utf-8"))
        inner = reply[0]["data"] if isinstance(reply, list) else reply["data"]
        decoded = json.loads(inner)
        for cm in decoded["cm"]:
            cm["id"] = str(int(cm["id"]) + course * 100000)
        for section in decoded["section"]:
            section["cmlist"] = [str(int(x) + course * 100000) for x in section["cmlist"]]
        text = "{" if course in self.broken else json.dumps(decoded)
        return httpx.Response(200, json=[{"error": False, "data": text}])


def _content(tmp_path: Path, site: ContentSite) -> tuple[Health, str | None]:
    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "moodle.jku.at"}]})
    r = runner(tmp_path, MoodleContentConnector(), handler=site)
    return r.run("moodle-content"), state(r, "moodle-content").last_error


def test_content_reads_only_this_terms_courses_and_opens_no_page(tmp_path: Path) -> None:
    site = ContentSite()
    assert _content(tmp_path, site) == (Health.OK, None)
    assert site.asked == [7, 8]
    assert site.paths == {"/my/", "/lib/ajax/service.php"}


def test_one_unreadable_course_is_visible_but_does_not_hide_the_others(tmp_path: Path) -> None:
    health, error = _content(tmp_path, ContentSite({8}))
    assert health is Health.DEGRADED and "course 8" in (error or "")


def test_no_readable_course_is_an_error(tmp_path: Path) -> None:
    assert _content(tmp_path, ContentSite({7, 8}))[0] is Health.BROKEN


def test_content_sync_is_off_by_default() -> None:
    assert Settings().moodle_content is False


def test_terms() -> None:
    days = {
        date(2030, 9, 30): "2030S",
        date(2030, 10, 1): "2030W",
        date(2031, 2, 28): "2030W",
        date(2031, 3, 1): "2031S",
    }
    assert {d: current_term(d) for d in days} == days
    assert sorted(["2031S", "2030W", "2030S"], key=term_order) == ["2030S", "2030W", "2031S"]


def _client(tmp_path: Path, *results: SyncResult) -> tuple[TestClient, Any]:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(list(results)))
    for _ in results:
        assert r.run("fake") is Health.OK, state(r).last_error
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: NOW)))
    client.post("/api/login", json={"password": PASSWORD})
    return client, r


def test_submitted_work_is_not_counted_as_open_on_the_course_page(tmp_path: Path) -> None:
    scope = SnapshotScope(
        "deadline", "moodle-ajax", NOW - timedelta(days=3650), NOW + timedelta(days=90)
    )
    export = DeadlineItem(
        "moodle-ical", "1", "Abgabe A", NOW + timedelta(days=3), term="2030W", lva_nrs=("123.456",)
    )
    listed = SyncResult(items=[MYJKU, deadline("1", "Abgabe A", 72)])
    in_export = SyncResult(items=[MYJKU, export])
    submitted = SyncResult(items=[MYJKU], snapshots=[scope])
    client, r = _client(tmp_path, listed, in_export)
    assert client.get("/api/courses").json()["courses"][0]["open_deadlines"] == 1
    r.connectors["fake"].outcomes.append(submitted)
    assert r.run("fake") is Health.OK
    page = client.get(f"/api/courses/{KEY}").json()
    assert [d["moodle_open"] for d in page["deadlines"]] == [False]
    assert page["open_deadlines"] == 0


def test_activity_stays_new_for_a_week_however_often_the_app_is_opened(tmp_path: Path) -> None:
    client, r = _client(tmp_path, first(), second())

    def new_files(now: datetime) -> list[str]:
        settings = Settings(scheduler=False, allowed_hosts=["testserver"])
        app = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: now)))
        app.cookies = client.cookies
        page = app.get(f"/api/courses/{KEY}").json()
        return [a["name"] for x in page["sections"] for a in x["activities"] if a["is_new"]]

    now = datetime.now(UTC)  # changes are stamped with the real time
    assert new_files(now) == ["Neu.pdf"]  # the first sync's files are not new
    client.post("/api/visit", headers={"content-type": "application/json"})
    assert new_files(now) == ["Neu.pdf"]
    assert new_files(now + timedelta(days=8)) == []


def test_meeting_duration_is_parsed_and_other_modules_have_no_end() -> None:
    from backend.connectors.moodle import parse

    fixture = Path(__file__).parents[1] / "fixtures" / "moodle" / "ajax_action_events.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    while not (isinstance(data, dict) and "events" in data):
        data = data[0] if isinstance(data, list) else data["data"]
    base = {**data["events"][0], "timeduration": 10800}
    data["events"] = [
        {**base, "id": 1, "modulename": "zoom"},
        {**base, "id": 2, "modulename": "assign"},
    ]
    zoom, assign = parse.parse_action_events(data)
    assert zoom.end == zoom.due + timedelta(hours=3) and assign.end is None


@pytest.mark.parametrize(
    ("page", "study", "same"),
    [
        ("UK 033/521", "521", True),  # real format: myJKU only knows the last part
        ("UK 033/521", "033 521", True),
        ("UK 033/521", "921", False),
        ("UK 033/521", "21", False),  # too short to prove anything
        ("UK 033/521", "", False),
        (None, "521", False),
    ],
)
def test_same_programme(page: str | None, study: str, same: bool) -> None:
    from backend.connectors.curriculum.connector import same_programme

    assert same_programme(page, study) is same


def test_deadlines_and_meetings_link_only_to_my_courses(tmp_path: Path) -> None:
    group = ("123.455", "123.456")  # Moodle covers a whole group, only 123.456 is mine
    items = [
        MYJKU,
        deadline("1", "Mine", 10, lva_nrs=group),
        deadline("2", "Foreign", 11, lva_nrs=("999.999",)),
        deadline("3", "Zoom", 2, module="meeting", lva_nrs=group),
    ]
    client, _ = _client(tmp_path, SyncResult(items=list(items)))
    keys = {d["title"]: d["course_key"] for d in client.get("/api/deadlines").json()}
    assert keys == {"Mine": KEY, "Foreign": None}
    today = client.get("/api/today").json()
    assert [d["course_key"] for d in today["deadlines_72h"]] == [KEY, None]
    assert [e["course_key"] for e in today["today"]] == [KEY]
    assert client.get(f"/api/courses/{KEY}").json()["open_deadlines"] == 1


def test_exam_course_has_a_page_and_begun_exams_are_not_upcoming(tmp_path: Path) -> None:
    def exam(n: str, hours: float, length: float | None) -> ExamItem:
        start = NOW + timedelta(hours=hours)
        end = start + timedelta(hours=length) if length else None
        return ExamItem("myjku", n, n, start, end, lva_nr="777.001", term="2030S")

    items = [
        exam("over", -5, 2),
        exam("running", -1, 2),
        exam("begun", -1, None),
        exam("next", 5, 2),
    ]
    client, _ = _client(tmp_path, SyncResult(items=list(items)))
    assert [x["title"] for x in client.get("/api/exams").json()["exams"]] == ["running", "next"]
    every = client.get("/api/exams?past=true").json()["exams"]
    assert [x["title"] for x in every] == ["over", "running", "begun", "next"]
    assert len(client.get("/api/courses/2030S-777.001").json()["exams"]) == 4


def test_as_of_is_when_that_part_was_refreshed(tmp_path: Path) -> None:
    grades = SnapshotScope("grade", "myjku")
    exams = SnapshotScope("exam", "myjku", window_start=NOW)
    full = SyncResult(items=[grade("g", "A", "2030S", "111.222")], snapshots=[grades, exams])
    partial = SyncResult(snapshots=[exams], warnings=["grades: HTTP 500"])
    client, r = _client(tmp_path, full)
    before = client.get("/api/grades").json()["as_of"]
    assert before is not None and before == client.get("/api/exams").json()["as_of"]
    r.connectors["fake"].outcomes.append(partial)
    assert r.run("fake") is Health.DEGRADED
    assert client.get("/api/grades").json()["as_of"] == before
    assert client.get("/api/exams").json()["as_of"] > before

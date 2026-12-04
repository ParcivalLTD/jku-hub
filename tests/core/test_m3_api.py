"""Milestone 3 API (backend/api/m3.py): Mensa, rooms, planner, study timer, course pages.

No network: the Studienhandbuch is a httpx.MockTransport that counts the requests it gets.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel

from backend.api import security
from backend.api.app import Runtime, create_app
from backend.connectors.base import SyncResult
from backend.connectors.curriculum.parse import parse_curriculum
from backend.connectors.mensa.parse import parse_menus
from backend.core.config import Settings
from backend.core.http import PoliteClient
from backend.core.models import Course, Grade, StoredFact, to_db
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # 10:00 in Vienna, term 2030W
FIXTURES = Path(__file__).parents[1] / "fixtures"
TERMS = ["2030W", "2031S", "2031W", "2032S", "2032W", "2033S", "2033W", "2034S"]
VL_DRACHENKUNDE = {"term": "2031S", "title": "Drachenkunde 1", "course_type": "VL"}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


class Clock:
    """The app's clock: moves only when a test says so."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def move(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class Studienhandbuch:
    """Stands in for studienhandbuch.jku.at. Counts requests; never opens a socket."""

    def __init__(self) -> None:
        self.status = 200
        self.urls: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        if self.status != 200:
            return httpx.Response(self.status)
        page = (FIXTURES / "curriculum" / "course_drachenkunde.html").read_text(encoding="utf-8")
        return httpx.Response(200, text=page)

    def client(self) -> PoliteClient:
        transport = httpx.MockTransport(self.handle)
        return PoliteClient(
            transport=transport, min_interval_s=0, jitter_s=0, max_retries=0, sleep=lambda _: None
        )


@dataclass
class Env:
    client: TestClient
    engine: Engine
    clock: Clock
    public: Studienhandbuch


@pytest.fixture
def env(tmp_path: Path) -> Env:
    security.set_ui_password(PASSWORD)
    clock, public = Clock(), Studienhandbuch()
    r = runner(tmp_path, FakeConnector(SyncResult()))
    curriculum = (FIXTURES / "curriculum" / "overview.html").read_text(encoding="utf-8")
    seed(
        r.engine,
        StoredFact(key="curriculum", value=parse_curriculum(curriculum).to_json(), updated_at=NOW),
    )
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    runtime = Runtime(r.engine, r, settings, now=clock, public_client=public.client)
    client = TestClient(create_app(runtime))
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return Env(client, r.engine, clock, public)


def seed(engine: Engine, *rows: SQLModel) -> None:
    with Session(engine) as s:
        s.add_all(rows)
        s.commit()


def grade(title: str, course_type: str, term: str, lva_nr: str) -> Grade:
    return Grade(
        source="myjku",
        source_id=f"{term}-{lva_nr}",
        first_seen_at=NOW,
        updated_at=NOW,
        content_hash="made-up",
        title=title,
        grade="gut",
        numeric=True,
        positive=True,
        gpa_relevant=True,
        gpa_value=2.0,
        ects=1.5,
        graded_on=date(2030, 7, 1),
        course_type=course_type,
        lva_nr=lva_nr,
        term=term,
    )


def with_done_ue(env: Env) -> None:
    """UE Drachenkunde 1 is passed (grade in 2030S)."""
    seed(env.engine, grade("Drachenkunde 1", "UE", "2030S", "123.456"))


def with_current_pr(env: Env) -> None:
    """PR Feuerlöschen für Anfänger is taken this term (myJKU)."""
    seed(
        env.engine,
        StoredFact(key="myjku:term", value={"term": "2030W"}, updated_at=NOW),
        Course(
            source="myjku",
            source_id="c1",
            first_seen_at=NOW,
            updated_at=NOW,
            content_hash="made-up",
            name="Feuerlöschen für Anfänger",
            course_type="PR",
            term="2030W",
            lva_nrs=["123.457"],
            ects=4.5,
        ),
    )


def planner(env: Env) -> dict[str, Any]:
    return env.client.get("/api/planner").json()


def course_rows(env: Env) -> list[dict[str, Any]]:
    return planner(env)["modules"][0]["courses"]


def plan(env: Env, **body: Any) -> Any:
    return env.client.post("/api/planner/items", json=body or VL_DRACHENKUNDE)


# --- login -----------------------------------------------------------------------------------

ROUTES = [
    ("GET", "/api/mensa", None),
    ("GET", "/api/rooms", None),
    ("GET", "/api/rooms/lookup?q=HS%201", None),
    ("GET", "/api/planner", None),
    ("POST", "/api/planner/items", VL_DRACHENKUNDE),
    ("PATCH", "/api/planner/items/1", {"term": "2031S"}),
    ("DELETE", "/api/planner/items/1", {}),
    ("GET", "/api/planner/courses/900002", None),
    ("GET", "/api/timer", None),
    ("POST", "/api/timer/start", {}),
    ("POST", "/api/timer/stop", {}),
    ("DELETE", "/api/timer/sessions/1", {}),
]


@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_every_milestone3_route_needs_a_login(env: Env, method: str, path: str, body: Any) -> None:
    env.client.cookies.clear()
    assert env.client.request(method, path, json=body).status_code == 401
    assert env.public.urls == []


# --- Mensa and rooms -------------------------------------------------------------------------


def test_mensa_is_empty_before_any_sync(env: Env) -> None:
    assert env.client.get("/api/mensa").json() == {"restaurants": [], "as_of": None}


def test_mensa_shows_the_stored_menus(env: Env) -> None:
    menus = json.loads((FIXTURES / "mensa" / "menus.json").read_text(encoding="utf-8"))
    stored = [r.to_json() for r in parse_menus(menus)]
    seed(env.engine, StoredFact(key="mensa", value=stored, updated_at=to_db(NOW)))
    body = env.client.get("/api/mensa").json()
    assert [r["name"] for r in body["restaurants"]] == [
        "Testmensa Nord & Bar",
        "Testkantine Süd",
    ]
    assert body["as_of"] == "2030-10-07T10:00:00+02:00"


def test_room_lookup_finds_lecture_hall_hs_1(env: Env) -> None:
    room = env.client.get("/api/rooms/lookup", params={"q": "HS 1"}).json()
    assert room["code"] == "K 041B"
    assert room["building_name"] == "Keplergebäude"
    assert room["alias"] == "HS 1"


def test_unknown_room_lookup_is_null(env: Env) -> None:
    reply = env.client.get("/api/rooms/lookup", params={"q": "XYZ 999"})
    assert reply.status_code == 200
    assert reply.json() is None


def test_room_list_has_halls_and_buildings(env: Env) -> None:
    body = env.client.get("/api/rooms").json()
    hall = next(h for h in body["halls"] if h["name"] == "HS 1")
    assert hall["code"] == "K 041B" and hall["building_name"] == "Keplergebäude"
    assert any(b["prefix"] == "K" and b["name"] == "Keplergebäude" for b in body["buildings"])


# --- planner ---------------------------------------------------------------------------------


def test_planner_shows_programme_terms_and_modules(env: Env) -> None:
    body = planner(env)
    assert body["programme"] == "Bachelorstudium Drachenkunde"
    assert body["version"] == "2030W"
    assert body["current_term"] == "2030W"
    assert body["terms"] == TERMS
    assert [m["name"] for m in body["modules"]] == [
        "Grundlagen",
        "Begleitende Inhalte",
        "Vertiefung",
        "Freie Flüge",
    ]


def test_statuses_done_current_and_open(env: Env) -> None:
    with_done_ue(env)
    with_current_pr(env)
    courses = course_rows(env)
    assert [c["status"] for c in courses] == ["done", "open", "current"]
    assert courses[0]["course_key"] == "2030S-123.456"
    assert courses[2]["course_key"] == "2030W-123.457"
    assert courses[1]["planned_term"] is None and courses[1]["plan_id"] is None


def test_planned_courses_count_towards_ects_planned(env: Env) -> None:
    reply = plan(env)
    assert reply.status_code == 201
    body = planner(env)
    module = body["modules"][0]
    assert module["ects_planned"] == 3.0
    assert module["courses"][1]["planned_term"] == "2031S"
    assert module["courses"][1]["plan_id"] == reply.json()["id"]
    assert {"term": "2031S", "ects": 3.0} in body["by_term"]
    assert len(body["by_term"]) == len(TERMS)


def test_plan_post_is_201_with_an_id(env: Env) -> None:
    reply = plan(env)
    assert reply.status_code == 201
    assert isinstance(reply.json()["id"], int)


def test_plan_post_of_unknown_course_is_404(env: Env) -> None:
    assert plan(env, term="2031S", title="Nicht im Curriculum", course_type="VL").status_code == 404


def test_plan_post_twice_is_409(env: Env) -> None:
    assert plan(env).status_code == 201
    assert plan(env).status_code == 409


def test_plan_post_of_a_done_course_is_409(env: Env) -> None:
    with_done_ue(env)
    body = {"term": "2031S", "title": "Drachenkunde 1", "course_type": "UE"}
    assert plan(env, **body).status_code == 409


def test_plan_post_of_a_current_course_is_409(env: Env) -> None:
    with_current_pr(env)
    body = {"term": "2031S", "title": "Feuerlöschen für Anfänger", "course_type": "PR"}
    assert plan(env, **body).status_code == 409


@pytest.mark.parametrize("term", ["2030S", "2035W", "2031X"])
def test_plan_post_term_outside_the_eight_terms_is_422(env: Env, term: str) -> None:
    assert plan(env, **{**VL_DRACHENKUNDE, "term": term}).status_code == 422


def test_last_of_the_eight_terms_can_be_planned(env: Env) -> None:
    assert plan(env, **{**VL_DRACHENKUNDE, "term": "2034S"}).status_code == 201


def test_move_and_delete_a_plan_item(env: Env) -> None:
    item = plan(env).json()["id"]
    url = f"/api/planner/items/{item}"
    assert env.client.patch(url, json={"term": "2032S"}).status_code == 204
    assert course_rows(env)[1]["planned_term"] == "2032S"
    assert env.client.patch(url, json={"term": "2030S"}).status_code == 422
    assert env.client.patch("/api/planner/items/999", json={"term": "2032S"}).status_code == 404

    assert env.client.request("DELETE", url, json={}).status_code == 204
    assert course_rows(env)[1]["plan_id"] is None
    assert env.client.request("DELETE", url, json={}).status_code == 404


# --- course pages ----------------------------------------------------------------------------


def test_course_page_is_fetched_once_and_then_stored(env: Env) -> None:
    first = env.client.get("/api/planner/courses/900002")
    assert first.status_code == 200
    body = first.json()
    assert body["page_id"] == 900002
    assert body["code"] == "DRK101"
    assert body["url"] == "https://studienhandbuch.jku.at/900002"
    assert body["fields"][0] == {"label": "Umfang", "text": "3,0 ECTS"}
    assert body["prerequisites"].startswith("Grundlagen der Drachenkunde")
    assert body["fetched_at"] == "2030-10-07T10:00:00+02:00"

    env.clock.move(days=1)
    assert env.client.get("/api/planner/courses/900002").json() == body
    assert env.public.urls == ["https://studienhandbuch.jku.at/900002"]


def test_stored_course_page_is_fetched_again_after_90_days(env: Env) -> None:
    env.client.get("/api/planner/courses/900002")
    env.clock.move(days=89)
    env.client.get("/api/planner/courses/900002")
    assert len(env.public.urls) == 1
    env.clock.move(days=2)
    env.client.get("/api/planner/courses/900002")
    assert len(env.public.urls) == 2


def test_page_outside_the_curriculum_is_404_and_not_requested(env: Env) -> None:
    assert env.client.get("/api/planner/courses/123456").status_code == 404
    assert env.public.urls == []


def test_studienhandbuch_http_500_is_503_and_nothing_is_stored(env: Env) -> None:
    env.public.status = 500
    reply = env.client.get("/api/planner/courses/900002")
    assert reply.status_code == 503
    assert "detail" in reply.json()
    env.public.status = 200
    assert env.client.get("/api/planner/courses/900002").status_code == 200
    assert len(env.public.urls) == 2


# --- study timer ----------------------------------------------------------------------------


def timer(env: Env) -> dict[str, Any]:
    return env.client.get("/api/timer").json()


def test_timer_is_empty_at_first(env: Env) -> None:
    body = timer(env)
    assert body["running"] is None
    assert body["today_minutes"] == 0
    assert body["sessions"] == [] and body["by_course"] == []
    assert len(body["week"]) == 7


def test_start_shows_running_then_stop_reports_minutes(env: Env) -> None:
    started = env.client.post("/api/timer/start", json={"note": "  Lesen  "})
    assert started.status_code == 201
    session = started.json()
    assert session["note"] == "Lesen" and session["course_key"] is None
    assert session["minutes"] == 0 and session["ended_at"] is None
    assert session["started_at"] == "2030-10-07T10:00:00+02:00"

    env.clock.move(minutes=5)
    assert timer(env)["running"]["minutes"] == 5

    env.clock.move(minutes=40)
    stopped = env.client.post("/api/timer/stop", json={})
    assert stopped.status_code == 200
    assert stopped.json()["minutes"] == 45
    assert stopped.json()["ended_at"] == "2030-10-07T10:45:00+02:00"
    assert timer(env)["running"] is None


def test_one_session_at_a_time(env: Env) -> None:
    assert env.client.post("/api/timer/stop", json={}).status_code == 409
    assert env.client.post("/api/timer/start", json={}).status_code == 201
    assert env.client.post("/api/timer/start", json={}).status_code == 409
    assert env.client.post("/api/timer/stop", json={}).status_code == 200
    assert env.client.post("/api/timer/stop", json={}).status_code == 409


def test_start_for_unknown_course_is_404(env: Env) -> None:
    reply = env.client.post("/api/timer/start", json={"course_key": "2030W-999.999"})
    assert reply.status_code == 404


def test_start_for_a_known_course_names_it(env: Env) -> None:
    with_done_ue(env)
    reply = env.client.post("/api/timer/start", json={"course_key": "2030S-123.456"})
    assert reply.status_code == 201
    assert reply.json()["course_title"] == "Drachenkunde 1"


def test_session_under_a_minute_counts_zero(env: Env) -> None:
    env.client.post("/api/timer/start", json={})
    env.clock.move(seconds=59)
    assert env.client.post("/api/timer/stop", json={}).json()["minutes"] == 0
    assert timer(env)["today_minutes"] == 0


def test_session_is_capped_at_twelve_hours(env: Env) -> None:
    env.client.post("/api/timer/start", json={})
    env.clock.move(hours=13)
    stopped = env.client.post("/api/timer/stop", json={}).json()
    assert stopped["minutes"] == 720
    assert stopped["ended_at"] == "2030-10-07T22:00:00+02:00"


def test_today_week_and_by_course_sums(env: Env) -> None:
    with_done_ue(env)
    key = "2030S-123.456"

    env.client.post("/api/timer/start", json={"course_key": key})
    env.clock.move(minutes=30)
    env.client.post("/api/timer/stop", json={})  # 30 minutes today, for the course

    env.clock.move(minutes=10)
    env.client.post("/api/timer/start", json={})
    env.clock.move(minutes=20)
    env.client.post("/api/timer/stop", json={})  # 20 minutes today, no course

    env.clock.now = NOW - timedelta(days=1)
    env.client.post("/api/timer/start", json={})
    env.clock.move(minutes=60)
    env.client.post("/api/timer/stop", json={})  # 60 minutes yesterday, no course

    env.clock.now = NOW + timedelta(hours=1)
    body = timer(env)
    assert body["today_minutes"] == 50
    assert body["week"][-2] == {"date": "2030-10-06", "minutes": 60}
    assert body["week"][-1] == {"date": "2030-10-07", "minutes": 50}
    assert body["by_course"] == [
        {"course_key": None, "title": None, "minutes": 80},
        {"course_key": key, "title": "Drachenkunde 1", "minutes": 30},
    ]
    assert [s["minutes"] for s in body["sessions"]] == [20, 30, 60]  # newest first


def test_deleting_a_session(env: Env) -> None:
    session = env.client.post("/api/timer/start", json={}).json()
    env.clock.move(minutes=15)
    env.client.post("/api/timer/stop", json={})
    url = f"/api/timer/sessions/{session['id']}"
    assert env.client.request("DELETE", url, json={}).status_code == 204
    assert timer(env)["sessions"] == []
    assert env.client.request("DELETE", url, json={}).status_code == 404


# --- added by the lead after the frontend review -------------------------------------------


def test_lead_running_session_is_capped_at_12_hours_in_every_view() -> None:
    from backend.api.m3 import session_minutes
    from backend.core.models import StudySession, to_db

    start = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)
    running = StudySession(started_at=to_db(start))
    assert session_minutes(running, start + timedelta(hours=30)) == 12 * 60
    assert session_minutes(running, start + timedelta(minutes=90)) == 90


def test_lead_course_listed_in_two_modules_is_planned_in_both_but_counted_once() -> None:
    from types import SimpleNamespace

    from backend.api.m3 import PlannerView
    from backend.connectors.curriculum.parse import CurriculumCourse
    from backend.core.models import PlanItem

    course = CurriculumCourse("UE", "Doppelt", 3.0, 9001, False)
    status = SimpleNamespace(
        status="open", course_key=None, title="Doppelt", course_type="UE", ects=3.0
    )
    view = PlannerView.__new__(PlannerView)
    view.terms = ["2030W", "2031S"]
    view.known = set()
    view.items = {
        ("UE", "Doppelt"): PlanItem(id=7, title="Doppelt", course_type="UE", term="2031S")
    }
    view.progress = SimpleNamespace(
        programme="P",
        version="V",
        modules=[
            SimpleNamespace(name=n, ects_required=6.0, ects_done=0.0, courses=[status])
            for n in ("A", "B")
        ],
    )
    view.rows = lambda: [(0, course, status), (1, course, status)]  # type: ignore[method-assign]
    body = view.to_json(datetime(2030, 10, 7).date())
    listings = [c for m in body["modules"] for c in m["courses"]]
    assert [(c["plan_id"], c["planned_term"]) for c in listings] == [(7, "2031S"), (7, "2031S")]
    assert sum(m["ects_planned"] for m in body["modules"]) == 3.0
    assert {t["term"]: t["ects"] for t in body["by_term"]}["2031S"] == 3.0

"""Sync runner health mapping and the HTTP API (no network, no real keyring)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from backend.api import security
from backend.api.app import Runtime, create_app
from backend.auth.engine import LoginFailed
from backend.auth.session import SessionStore
from backend.connectors.base import (
    AuthRequired,
    DeadlineItem,
    EventItem,
    Health,
    SnapshotScope,
    SourceChanged,
    SyncContext,
    SyncResult,
    Unavailable,
)
from backend.connectors.feeds import KUSSS_SECRET
from backend.connectors.kusss.connector import KusssIcalConnector
from backend.connectors.moodle.connector import MoodleAjaxConnector
from backend.core.config import Settings
from backend.core.db import make_engine
from backend.core.http import PoliteClient
from backend.core.models import ConnectorState
from backend.core.secrets import put_json
from backend.sync.runner import SyncRunner
from tests.core.test_auth import MemoryKeyring

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # a Monday, 10:00 in Vienna
PASSWORD = "correct horse battery"
JSON = {"content-type": "application/json"}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


class FakeConnector:
    label = "Fake"
    interval_s = 60

    def __init__(self, outcome: Any, name: str = "fake", needs_session: bool = False) -> None:
        self.name = name
        self.needs_session = needs_session
        self.outcomes = outcome if isinstance(outcome, list) else [outcome]
        self.calls = 0

    def sync(self, ctx: SyncContext) -> SyncResult:
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, SyncResult)
        return outcome


class FakeAuth:
    busy = False

    def __init__(self, error: LoginFailed | None = None) -> None:
        self.error = error
        self.logins = 0
        self.calls: list[tuple[bool, bool]] = []  # (headed, owner_requested)

    def login(
        self, *, headed: bool, timeout_s: float | None = None, owner_requested: bool = False
    ) -> list[str]:
        self.logins += 1
        self.calls.append((headed, owner_requested))
        if self.error:
            raise self.error
        SessionStore().save(
            {"cookies": [{"name": "a", "value": "b", "domain": "moodle.jku.at", "path": "/"}]}
        )
        return ["moodle"]


def runner(
    tmp_path: Path, *connectors: Any, auth: FakeAuth | None = None, handler: Any = None
) -> SyncRunner:
    def client(store: SessionStore) -> PoliteClient:
        transport = httpx.MockTransport(handler or (lambda r: httpx.Response(500)))
        return PoliteClient(
            transport=transport, min_interval_s=0, jitter_s=0, max_retries=0, sleep=lambda _: None
        )

    engine = make_engine(tmp_path / "t.sqlite3")
    return SyncRunner(engine, list(connectors), SessionStore(), auth or FakeAuth(), client)  # type: ignore[arg-type]


def state(r: SyncRunner, name: str = "fake") -> ConnectorState:
    with Session(r.engine) as s:
        found = s.get(ConnectorState, name)
        assert found is not None
        return found


@pytest.mark.parametrize(
    ("outcome", "health"),
    [
        (SyncResult(), Health.OK),
        (SyncResult(warnings=["partly"]), Health.DEGRADED),
        (Unavailable("host down"), Health.DEGRADED),
        (SourceChanged("format changed"), Health.BROKEN),
        (AuthRequired("expired"), Health.AUTH_REQUIRED),
    ],
)
def test_every_outcome_is_visible(tmp_path: Path, outcome: Any, health: Health) -> None:
    r = runner(tmp_path, FakeConnector(outcome))
    assert r.run("fake") is health
    assert state(r).health == health.value
    succeeded = state(r).last_success_at is not None
    assert succeeded == (health is Health.OK or isinstance(outcome, SyncResult))


def test_unexpected_errors_reach_the_ui_without_leaking_urls(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    r = runner(tmp_path, FakeConnector(RuntimeError("https://x/?token=SECRET42")))
    assert r.run("fake") is Health.BROKEN
    assert "RuntimeError" in (state(r).last_error or "")
    assert "SECRET42" not in (state(r).last_error or "") + caplog.text
    assert "RuntimeError" in caplog.text


def test_rejected_snapshot_changes_no_data_at_all(tmp_path: Path) -> None:
    now = datetime.now(UTC)

    def ev(n: int) -> EventItem:
        start = now + timedelta(days=1, hours=n)
        return EventItem("s", f"u{n}", f"u{n}", "course", f"C{n}", start, start)

    scope = SnapshotScope("event", "s")
    full = SyncResult(items=[ev(n) for n in range(20)], snapshots=[scope])
    tiny = SyncResult(items=[ev(0), ev(99)], snapshots=[scope])
    r = runner(tmp_path, FakeConnector([full, tiny]))
    assert r.run("fake") is Health.OK
    assert r.run("fake") is Health.BROKEN
    from sqlmodel import select

    from backend.core.models import CourseEvent

    with Session(r.engine) as s:
        assert len(s.exec(select(CourseEvent)).all()) == 20  # ev(99) was rolled back too


def test_expired_session_logs_in_once_and_retries(tmp_path: Path) -> None:
    auth = FakeAuth()
    c = FakeConnector([AuthRequired("expired"), SyncResult()], needs_session=True)
    r = runner(tmp_path, c, auth=auth)
    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "moodle.jku.at"}]})
    assert r.run("fake") is Health.OK
    assert (auth.logins, c.calls) == (1, 2)


def test_failed_login_is_reported_and_not_looped(tmp_path: Path) -> None:
    auth = FakeAuth(LoginFailed("automatic login is paused: rejected"))
    c = FakeConnector(SyncResult(), needs_session=True)
    r = runner(tmp_path, c, auth=auth)
    assert r.run("fake") is Health.AUTH_REQUIRED
    assert (auth.logins, c.calls) == (1, 0)
    assert "paused" in (state(r).last_error or "")


def test_kusss_connector_reports_a_dead_link(tmp_path: Path) -> None:
    put_json(
        KUSSS_SECRET, ["https://www.kusss.jku.at/kusss/published-calendar.action?token=t&lang=de"]
    )
    for reply in (httpx.Response(200, text=""), httpx.Response(404)):
        r = runner(tmp_path, KusssIcalConnector(), handler=lambda _, reply=reply: reply)
        assert r.run("kusss-ical") is Health.BROKEN
        assert "calendar link" in (state(r, "kusss-ical").last_error or "")


def test_moodle_guest_page_is_not_a_session(tmp_path: Path) -> None:
    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "moodle.jku.at"}]})
    auth = FakeAuth(LoginFailed("no credentials"))
    guest = httpx.Response(200, text='M.cfg = {"sesskey":"guestkey"}')
    r = runner(tmp_path, MoodleAjaxConnector(), auth=auth, handler=lambda _: guest)
    assert r.run("moodle-ajax") is Health.AUTH_REQUIRED


# --- API -----------------------------------------------------------------------------------------


def demo() -> SyncResult:
    def ev(n: int, hours: float) -> EventItem:
        start = NOW + timedelta(hours=hours)
        return EventItem(
            "kusss-ical",
            f"u{n}",
            f"u{n}",
            "course",
            f"C{n}",
            start,
            start + timedelta(hours=1),
            location="HS 1",
        )

    return SyncResult(
        items=[
            ev(1, 2),
            ev(2, 5),
            ev(3, 26),
            DeadlineItem("moodle-ajax", "1", "Soon", NOW + timedelta(hours=10)),
            DeadlineItem("moodle-ajax", "2", "Later", NOW + timedelta(days=9)),
            DeadlineItem("moodle-ajax", "3", "Late", NOW - timedelta(days=1)),
        ]
    )


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(demo()))
    assert r.run("fake") is Health.OK
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<title>app</title>", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("private", encoding="utf-8")
    settings = Settings(scheduler=False, frontend_dir=web, allowed_hosts=["testserver"])
    return TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: NOW)))


@pytest.fixture
def signed_in(api: TestClient) -> TestClient:
    assert api.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return api


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/today"),
        ("GET", "/api/week"),
        ("GET", "/api/deadlines"),
        ("GET", "/api/connectors"),
        ("POST", "/api/visit"),
        ("POST", "/api/sync"),
        ("POST", "/api/auth/relogin"),
        ("PATCH", "/api/deadlines/1"),
    ],
)
def test_everything_needs_a_login(api: TestClient, method: str, path: str) -> None:
    assert api.request(method, path, json={} if method != "GET" else None).status_code == 401


def test_login_throttling_and_logout(api: TestClient) -> None:
    assert api.get("/api/session").json() == {"authenticated": False, "password_set": True}
    for _ in range(5):
        assert api.post("/api/login", json={"password": "wrong"}).status_code == 401
    assert api.post("/api/login", json={"password": PASSWORD}).status_code == 429


def test_session_cookie_is_strict_and_logout_ends_it(api: TestClient) -> None:
    cookie = api.post("/api/login", json={"password": PASSWORD}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = api.cookies[security.COOKIE]
    assert api.get("/api/today").status_code == 200
    assert api.post("/api/logout", headers=JSON).status_code == 204
    api.cookies.set(security.COOKIE, token)
    assert api.get("/api/today").status_code == 401


def test_cross_site_requests_are_refused(signed_in: TestClient) -> None:
    evil = {"origin": "https://evil.example", **JSON}
    assert signed_in.post("/api/visit", headers=evil).status_code == 403
    form = {"content-type": "application/x-www-form-urlencoded"}
    assert signed_in.post("/api/visit", headers=form).status_code == 415
    assert signed_in.get("/api/today", headers={"host": "evil.example"}).status_code == 400


def test_today(signed_in: TestClient) -> None:
    body = signed_in.get("/api/today").json()
    assert body["next_event"]["title"] == "C1" and body["minutes_until_next"] == 120
    assert [e["title"] for e in body["today"]] == ["C1", "C2"]
    assert body["next_event"]["start"] == "2030-10-07T12:00:00+02:00"
    assert [d["title"] for d in body["deadlines_72h"]] == ["Soon"]
    assert body["last_visit_at"] is None


def test_week_and_deadlines(signed_in: TestClient) -> None:
    week = signed_in.get("/api/week?start=2030-10-09").json()
    assert week["week_start"] == "2030-10-07" and len(week["days"]) == 7
    assert [len(d["events"]) for d in week["days"]][:3] == [2, 1, 0]
    items = signed_in.get("/api/deadlines").json()
    assert [(d["title"], d["overdue"]) for d in items] == [
        ("Late", True),
        ("Soon", False),
        ("Later", False),
    ]
    done = signed_in.patch(f"/api/deadlines/{items[1]['id']}", json={"done": True}).json()
    assert done["done"] is True
    assert [d["title"] for d in signed_in.get("/api/deadlines").json()] == ["Late", "Later"]
    assert signed_in.get("/api/today").json()["deadlines_72h"] == []
    assert signed_in.patch("/api/deadlines/999", json={"done": True}).status_code == 404


def test_connectors_visit_and_unknown_routes(signed_in: TestClient) -> None:
    (c,) = signed_in.get("/api/connectors").json()
    assert (c["name"], c["health"], c["last_error"]) == ("fake", "ok", None)
    assert signed_in.post("/api/visit", headers=JSON).status_code == 204
    assert signed_in.get("/api/today").json()["last_visit_at"].startswith("2030-10-07T10:00")
    assert signed_in.post("/api/sync", json={"connector": "nope"}).status_code == 404
    assert signed_in.get("/api/nope").status_code == 404


def test_frontend_fallback_cannot_escape_its_folder(api: TestClient) -> None:
    assert "<title>app</title>" in api.get("/week").text
    for path in ("/..%2foutside.txt", "/%2e%2e/outside.txt", "/..%5coutside.txt"):
        assert "private" not in api.get(path).text


def test_no_password_means_no_access(tmp_path: Path) -> None:
    r = runner(tmp_path, FakeConnector(demo()))
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings)))
    assert client.get("/api/session").json()["password_set"] is False
    assert client.post("/api/login", json={"password": ""}).status_code == 401
    assert client.get("/api/today").status_code == 401


def test_submitted_or_done_work_is_never_overdue(tmp_path: Path) -> None:
    from sqlmodel import select

    from backend.api.app import deadline_json
    from backend.core.models import Deadline

    r = runner(tmp_path, FakeConnector(demo()))
    r.run("fake")
    with Session(r.engine) as s:
        late = s.exec(select(Deadline).where(Deadline.title == "Late")).one()
        assert deadline_json(late, NOW)["overdue"] is True
        late.moodle_open = False  # left Moodle's timeline: submitted or closed
        assert deadline_json(late, NOW)["overdue"] is False
        late.moodle_open, late.done = True, True
        assert deadline_json(late, NOW)["overdue"] is False


def test_removing_the_ui_password_ends_access(signed_in: TestClient) -> None:
    from backend.core.secrets import delete_blob

    assert signed_in.get("/api/today").status_code == 200
    delete_blob("ui-password")
    assert signed_in.get("/api/today").status_code == 401


def test_zero_length_event_does_not_break_today(tmp_path: Path) -> None:
    """The real KUSSS feed contains an event whose end equals its start."""
    start = NOW + timedelta(hours=1)
    item = EventItem("kusss-ical", "z", "z", "course", "Zero", start, start)
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult(items=[item])))
    r.run("fake")
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: NOW)))
    client.post("/api/login", json={"password": PASSWORD})
    body = client.get("/api/today").json()
    assert body["next_event"]["title"] == "Zero"
    assert [e["title"] for e in body["today"]] == ["Zero"]


def _feed(summary: str, uid: str = "at-jku-kusss-coursedate-") -> str:
    events = "".join(
        "BEGIN:VEVENT\r\n"
        f"UID:{uid}{n}\r\nSUMMARY:{summary}\r\n"
        f"DTSTART:203010{n + 10}T080000Z\r\nDTEND:203010{n + 10}T090000Z\r\nEND:VEVENT\r\n"
        for n in range(5)
    )
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\n{events}END:VCALENDAR\r\n"


@pytest.mark.parametrize(
    ("feed", "health", "text"),
    [
        (_feed("Title / Lecturer / (123456/2030W)"), Health.OK, None),
        (_feed("Title by Lecturer"), Health.DEGRADED, "title format"),
        (
            _feed("Title / Lecturer / (123456/2030W)", "something-new-"),
            Health.DEGRADED,
            "unknown kind",
        ),
    ],
)
def test_kusss_format_drift_is_visible(
    tmp_path: Path, feed: str, health: Health, text: str | None
) -> None:
    put_json(KUSSS_SECRET, ["https://www.kusss.jku.at/kusss/published-calendar.action?token=t"])
    reply = httpx.Response(200, text=feed, headers={"content-type": "text/calendar"})
    r = runner(tmp_path, KusssIcalConnector(), handler=lambda _: reply)
    assert r.run("kusss-ical") is health
    error = state(r, "kusss-ical").last_error
    assert error is None if text is None else text in (error or "")


class FakeMoodle:
    """Answers like the real site: paged timeline, and course paging that repeats itself."""

    def __init__(self, events: int, courses: int = 3) -> None:
        self.events = events
        self.courses = courses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/my/":
            page = '{"sesskey":"k1"}<a href="https://moodle.jku.at/login/logout.php?sesskey=k1">'
            return httpx.Response(200, text=page)
        (call,) = json.loads(request.content)
        args = call["args"]
        self.calls.append((call["methodname"], args))
        data = self.course_data(args) if "courses" in call["methodname"] else self.event_data(args)
        return httpx.Response(200, json=[{"error": False, "data": data}])

    def course_data(self, args: dict[str, Any]) -> dict[str, Any]:
        rows = [
            {
                "id": n,
                "fullname": f"Course {n}",
                "shortname": f"c{n}",
                "idnumber": "",
                "viewurl": f"https://moodle.jku.at/course/view.php?id={n}",
                "progress": 0,
                "hasprogress": True,
                "coursecategory": "x",
                "startdate": 0,
                "enddate": 0,
                "visible": True,
                "hidden": False,
            }
            for n in range(1, self.courses + 1)
        ]
        return {"courses": rows, "nextoffset": self.courses}  # ignores the offset, as seen live

    def event_data(self, args: dict[str, Any]) -> dict[str, Any]:
        fixture = Path(__file__).parents[1] / "fixtures" / "moodle"
        template = next(
            json.loads(f.read_text(encoding="utf-8")) for f in sorted(fixture.glob("*action*.json"))
        )
        while not (isinstance(template, dict) and "events" in template):
            template = template[0] if isinstance(template, list) else template["data"]
        first = args.get("aftereventid", 0) + 1
        ids = range(first, min(first + args["limitnum"], self.events + 1))
        rows = [{**template["events"][0], "id": n} for n in ids]
        return {"events": rows, "firstid": first, "lastid": rows[-1]["id"] if rows else 0}


def _moodle(tmp_path: Path, site: FakeMoodle) -> SyncRunner:
    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "moodle.jku.at"}]})
    return runner(tmp_path, MoodleAjaxConnector(), handler=site)


def test_moodle_sync_pages_the_timeline_but_not_the_courses(tmp_path: Path) -> None:
    from sqlmodel import select

    from backend.core.models import Course, Deadline

    site = FakeMoodle(events=120)
    r = _moodle(tmp_path, site)
    assert r.run("moodle-ajax") is Health.OK, state(r, "moodle-ajax").last_error
    with Session(r.engine) as s:
        assert len(s.exec(select(Course)).all()) == 3
        assert len(s.exec(select(Deadline)).all()) == 120
    names = [name for name, _ in site.calls]
    assert names.count("core_course_get_enrolled_courses_by_timeline_classification") == 1
    assert names.count("core_calendar_get_action_events_by_timesort") == 3
    assert site.calls[0][1]["limit"] == 0


def test_moodle_without_any_course_is_suspicious(tmp_path: Path) -> None:
    r = _moodle(tmp_path, FakeMoodle(events=1, courses=0))
    assert r.run("moodle-ajax") is Health.DEGRADED


def test_meetings_are_not_listed_as_deadlines(tmp_path: Path) -> None:
    items = [
        DeadlineItem("moodle-ajax", "1", "Homework", NOW + timedelta(hours=5), module="assign"),
        DeadlineItem("moodle-ajax", "2", "Zoom", NOW + timedelta(hours=5), module="meeting"),
    ]
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult(items=list(items))))
    r.run("fake")
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: NOW)))
    client.post("/api/login", json={"password": PASSWORD})
    assert [d["title"] for d in client.get("/api/deadlines").json()] == ["Homework"]
    assert [d["title"] for d in client.get("/api/today").json()["deadlines_72h"]] == ["Homework"]


def test_zoom_is_parsed_as_a_meeting() -> None:
    from backend.connectors.moodle import parse

    fixture = Path(__file__).parents[1] / "fixtures" / "moodle" / "ajax_action_events.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    while not (isinstance(data, dict) and "events" in data):
        data = data[0] if isinstance(data, list) else data["data"]
    data["events"] = [{**data["events"][0], "modulename": "zoom"}]
    assert [d.module for d in parse.parse_action_events(data)] == ["meeting"]


def test_failed_manual_login_is_visible_in_the_ui(tmp_path: Path) -> None:
    security.set_ui_password(PASSWORD)
    auth = FakeAuth(LoginFailed("the login window was closed before the login finished"))
    expired = FakeConnector(AuthRequired("expired"), "session", needs_session=True)
    feed = FakeConnector(SyncResult(), "feed")
    r = runner(tmp_path, expired, feed, auth=auth)
    r.run("session")
    r.run("feed")
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings)))
    client.post("/api/login", json={"password": PASSWORD})
    assert client.post("/api/auth/relogin", headers=JSON).status_code == 202
    for _ in range(50):
        found = {c["name"]: c for c in client.get("/api/connectors").json()}
        if "manual login failed" in (found["session"]["last_error"] or ""):
            break
        time.sleep(0.05)
    assert found["session"]["last_error"].startswith("manual login failed: the login window")
    assert found["session"]["health"] == "auth_required"
    assert found["feed"]["last_error"] is None


def test_class_moved_to_other_week_is_still_mentioned_in_the_old_one(tmp_path: Path) -> None:
    def at(days: float) -> SyncResult:
        start = NOW + timedelta(days=days)
        item = EventItem(
            "kusss-ical", "u", "u", "course", "Moved", start, start + timedelta(hours=1)
        )
        return SyncResult(items=[item])

    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector([at(1), at(8)]))
    r.run("fake")
    r.run("fake")
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    now = datetime.now(UTC)  # changes are stamped with the real time
    client = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: now)))
    client.post("/api/login", json={"password": PASSWORD})
    for start in ("2030-10-07", "2030-10-14"):
        week = client.get(f"/api/week?start={start}").json()
        assert [c["kind"] for c in week["changes"]] == ["moved"], start
    assert client.get("/api/week?start=2030-10-21").json()["changes"] == []

"""Settings, calendar feed and local AI routes (backend/api/integrations.py).

No network: the local model server is an httpx.MockTransport that records what it gets.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel

from backend.api import security
from backend.api.app import Runtime, create_app
from backend.connectors.base import SyncResult
from backend.core.config import Settings
from backend.core.models import AppState, CourseEvent, Deadline, StoredFact
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner

NOW = datetime(2030, 10, 9, 8, 0, tzinfo=UTC)  # Wednesday, 10:00 in Vienna
JSON = {"content-type": "application/json"}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


@dataclass
class FakeOllama:
    models: list[str] = field(default_factory=lambda: ["qwen-test:9b"])
    answer: str = "Monday: work on Abgabe Drachenfutter 14:00-16:00."
    status: int = 200
    down: bool = False
    requests: list[httpx.Request] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("refused")
        if self.status != 200:
            return httpx.Response(self.status)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in self.models]})
        if request.url.path == "/api/chat":
            return httpx.Response(
                200, json={"message": {"role": "assistant", "content": self.answer}}
            )
        return httpx.Response(404)

    def chats(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests if r.url.path == "/api/chat"]


@dataclass
class Env:
    client: TestClient
    anonymous: TestClient
    engine: Engine
    ollama: FakeOllama


def make_env(tmp_path: Path, **settings: Any) -> Env:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult()))
    ollama = FakeOllama()
    runtime = Runtime(
        r.engine,
        r,
        Settings(scheduler=False, allowed_hosts=["testserver"], **settings),
        now=lambda: NOW,
        ai_transport=httpx.MockTransport(ollama.handle),
    )
    app = create_app(runtime)
    client = TestClient(app)
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return Env(client, TestClient(app), r.engine, ollama)


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return make_env(tmp_path)


def seed(engine: Engine, *rows: SQLModel) -> None:
    with Session(engine) as s:
        s.add_all(rows)
        s.commit()


def tracked(source_id: str) -> dict[str, Any]:
    return {
        "source": "test",
        "source_id": source_id,
        "first_seen_at": NOW,
        "updated_at": NOW,
        "content_hash": "x",
    }


def klass(source_id: str, start: datetime, title: str = "Drachenkunde 1") -> CourseEvent:
    return CourseEvent(
        **tracked(source_id),
        uid=source_id,
        kind="class",
        title=title,
        start=start,
        end=start + timedelta(minutes=90),
        course_type="VL",
        location="HS 1",
    )


def deadline(source_id: str, due: datetime, title: str = "Abgabe Drachenfutter") -> Deadline:
    return Deadline(**tracked(source_id), title=title, due=due, moodle_open=True)


# -- settings ------------------------------------------------------------------------------


def test_settings_need_login(env: Env) -> None:
    assert env.anonymous.get("/api/settings").status_code == 401
    assert env.anonymous.post("/api/feed/rotate", json={}).status_code == 401
    assert env.anonymous.post("/api/feed/disable", json={}).status_code == 401
    assert env.anonymous.post("/api/ai/weekly-plan", json={}).status_code == 401


def test_settings_defaults_everything_off(env: Env) -> None:
    body = env.client.get("/api/settings").json()
    assert body == {
        "feed": {"enabled": False, "path": None},
        "notifications": {
            "configured": False,
            "target": None,
            "details": False,
            "last_sent_at": None,
            "last_error": None,
            "refused": None,
        },
        "ai": {"enabled": False, "model": None, "reachable": None},
        "moodle_content": False,
    }
    assert env.ollama.requests == []  # AI off: the model server is not even asked


def test_notification_target_never_shows_credentials(tmp_path: Path) -> None:
    e = make_env(tmp_path, ntfy_url="https://me:Zq8pass@ntfy.example.org/jkuhub-abc?auth=Tk9secret")
    n = e.client.get("/api/settings").json()["notifications"]
    assert n["configured"] is True
    assert n["target"] == "ntfy.example.org/jkuhub-abc"
    assert "Zq8pass" not in json.dumps(n) and "Tk9secret" not in json.dumps(n)
    assert n["refused"] is not None  # credentials in the URL are refused


@pytest.mark.parametrize(
    ("url", "allow_public", "ok"),
    [
        ("https://ntfy.example.org/jkuhub-abc", False, True),
        ("https://ntfy.sh/jkuhub-abc", False, False),
        ("https://NTFY.SH/jkuhub-abc", False, False),
        ("https://ntfy.sh/jkuhub-abc", True, True),
        ("http://ntfy.example.org/jkuhub-abc", False, False),
        ("http://127.0.0.1:2586/jkuhub-abc", False, True),
        ("https://ntfy.example.org/", False, False),
    ],
)
def test_notification_target_rules(tmp_path: Path, url: str, allow_public: bool, ok: bool) -> None:
    e = make_env(tmp_path, ntfy_url=url, ntfy_allow_public=allow_public)
    refused = e.client.get("/api/settings").json()["notifications"]["refused"]
    assert (refused is None) is ok, refused


def test_notification_state_is_reported(env: Env) -> None:
    seed(
        env.engine,
        AppState(key="notify:last_sent_at", value=(NOW - timedelta(hours=1)).isoformat()),
        AppState(key="notify:last_error", value="the ntfy server answered 403"),
    )
    n = env.client.get("/api/settings").json()["notifications"]
    assert n["last_sent_at"] == "2030-10-09T09:00:00+02:00"
    assert n["last_error"] == "the ntfy server answered 403"


# -- calendar feed -------------------------------------------------------------------------


def test_feed_rotate_serve_rotate_disable(env: Env) -> None:
    seed(env.engine, klass("a", NOW + timedelta(hours=2)), deadline("d", NOW + timedelta(days=1)))
    path = env.client.post("/api/feed/rotate", json={}).json()["path"]
    assert path.startswith("/feed/") and path.endswith(".ics")
    assert env.client.get("/api/settings").json()["feed"] == {"enabled": True, "path": path}

    r = env.anonymous.get(path)  # calendar apps have no UI session
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    assert r.headers["cache-control"] == "no-store"
    found = [str(e["SUMMARY"]) for e in Calendar.from_ical(r.content).walk("VEVENT")]
    assert sorted(found) == ["Abgabe Drachenfutter", "Drachenkunde 1 (VL)"]

    newer = env.client.post("/api/feed/rotate", json={}).json()["path"]
    assert newer != path
    assert env.anonymous.get(path).status_code == 404  # the old link stops working
    assert env.anonymous.get(newer).status_code == 200

    assert env.client.post("/api/feed/disable", json={}).status_code == 204
    assert env.anonymous.get(newer).status_code == 404
    assert env.client.get("/api/settings").json()["feed"] == {"enabled": False, "path": None}


def test_feed_secret_is_not_in_the_database(env: Env, tmp_path: Path) -> None:
    path = env.client.post("/api/feed/rotate", json={}).json()["path"]
    secret = path.removeprefix("/feed/").removesuffix(".ics")
    assert len(secret) == 43
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert secret.encode() not in f.read_bytes(), f.name


def test_feed_wrong_or_malformed_secrets(env: Env) -> None:
    path = env.client.post("/api/feed/rotate", json={}).json()["path"]
    secret = path.removeprefix("/feed/").removesuffix(".ics")
    wrong = ("A" if secret[0] != "A" else "B") + secret[1:]
    for bad in (
        f"/feed/{wrong}.ics",
        f"/feed/{secret[:-1]}.ics",
        f"/feed/{secret}x.ics",
        f"/feed/{secret}",
        f"/feed/{secret}.ics/x",
        "/feed/.ics",
        "/feed/",
        f"/feed/{secret.upper() if secret.upper() != secret else secret.lower()}.ics",
    ):
        r = env.anonymous.get(bad)
        assert r.status_code == 404, bad
        assert "VCALENDAR" not in r.text and "<html" not in r.text.lower(), bad


def test_feed_without_secret_is_404(env: Env) -> None:
    assert env.anonymous.get("/feed/" + "A" * 43 + ".ics").status_code == 404


def test_feed_rotate_needs_json_and_same_origin(env: Env) -> None:
    assert env.client.post("/api/feed/rotate", content="{}").status_code == 415
    r = env.client.post("/api/feed/rotate", json={}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    assert env.client.get("/api/settings").json()["feed"]["enabled"] is False


def test_feed_includes_registration_periods(env: Env) -> None:
    seed(
        env.engine,
        StoredFact(
            key="myjku:terms",
            value=[
                {
                    "term": "2031S",
                    "periods": [
                        {"kind": "mainRegistration", "start": "2031-02-01", "end": "2031-02-28"}
                    ],
                }
            ],
            updated_at=NOW,
        ),
    )
    path = env.client.post("/api/feed/rotate", json={}).json()["path"]
    found = [
        str(e["SUMMARY"])
        for e in Calendar.from_ical(env.anonymous.get(path).content).walk("VEVENT")
    ]
    assert found == ["LVA-Anmeldung 2031S"]


# -- local AI ------------------------------------------------------------------------------


def test_ai_off_is_409_and_asks_nobody(env: Env) -> None:
    r = env.client.post("/api/ai/weekly-plan", json={})
    assert r.status_code == 409
    assert env.ollama.requests == []


def test_ai_status_when_on(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True)
    assert e.client.get("/api/settings").json()["ai"] == {
        "enabled": True,
        "model": "qwen-test:9b",
        "reachable": True,
    }
    e.ollama.down = True
    assert e.client.get("/api/settings").json()["ai"]["reachable"] is False


def test_ai_configured_model_must_be_installed(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True, ai_model="missing")
    assert e.client.get("/api/settings").json()["ai"] == {
        "enabled": True,
        "model": "missing",
        "reachable": False,
    }
    r = e.client.post("/api/ai/weekly-plan", json={})
    assert r.status_code == 503
    assert "not installed" in r.json()["detail"]


def test_ai_weekly_plan(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True, ai_model="qwen-test")
    e.ollama.models = ["qwen-test:latest"]
    seed(
        e.engine,
        klass("mon", datetime(2030, 10, 7, 8, 0, tzinfo=UTC)),
        klass("next-week", datetime(2030, 10, 14, 8, 0, tzinfo=UTC), title="Nächste Woche"),
        deadline("d", NOW + timedelta(days=2)),
        deadline("past", NOW - timedelta(days=1), title="Schon vorbei"),
    )
    r = e.client.post("/api/ai/weekly-plan", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["text"] == e.ollama.answer
    assert body["model"] == "qwen-test"
    assert body["week_start"] == "2030-10-07"
    [chat] = e.ollama.chats()
    prompt = chat["messages"][1]["content"]
    assert "Drachenkunde 1" in prompt and "Abgabe Drachenfutter" in prompt
    assert "Nächste Woche" not in prompt and "Schon vorbei" not in prompt
    assert chat["stream"] is False


def test_ai_week_start_is_a_monday(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True)
    r = e.client.post("/api/ai/weekly-plan", json={"week_start": "2030-10-16"})
    assert r.json()["week_start"] == "2030-10-14"


def test_ai_unreachable_is_503(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True)
    e.ollama.down = True
    r = e.client.post("/api/ai/weekly-plan", json={})
    assert r.status_code == 503
    assert r.json()["detail"] == "the local model server is not reachable"


def test_ai_think_blocks_are_removed(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True)
    e.ollama.answer = "<think>secret reasoning</think>\nMonday: rest."
    assert e.client.post("/api/ai/weekly-plan", json={}).json()["text"] == "Monday: rest."


def test_ai_remote_url_refused_without_permission(tmp_path: Path) -> None:
    e = make_env(tmp_path, ai=True, ai_url="http://192.168.1.20:11434")
    assert e.client.get("/api/settings").json()["ai"]["reachable"] is False
    r = e.client.post("/api/ai/weekly-plan", json={})
    assert r.status_code == 503
    assert e.ollama.requests == []
    (tmp_path / "b").mkdir()
    allowed = make_env(
        tmp_path / "b", ai=True, ai_url="http://192.168.1.20:11434", ai_allow_remote=True
    )
    assert allowed.client.get("/api/settings").json()["ai"]["reachable"] is True

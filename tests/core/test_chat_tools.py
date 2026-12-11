"""The chat assistant's read-only tools (backend/ai/tools.py): each one is its GET endpoint."""

from __future__ import annotations

import inspect
import json
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import keyring
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, select

from backend.ai import tools
from backend.api import security
from backend.api.app import Runtime, create_app
from backend.connectors.base import Health
from backend.connectors.curriculum.parse import parse_curriculum
from backend.connectors.mensa.parse import parse_menus
from backend.core.config import Settings
from backend.core.db import set_state
from backend.core.models import AppState, PlanItem, StoredFact, StudySession, to_db
from tests.core.test_auth import MemoryKeyring
from tests.core.test_m2_api import KEY, NOW, first, second
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner

FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    """The milestone 2 data, plus a curriculum, Mensa menus, a study plan and study sessions."""
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector([first(), second()]))
    assert r.run("fake") is Health.OK
    with Session(r.engine) as s:
        set_state(s, "last_visit_at", (NOW - timedelta(days=1)).isoformat())
        s.commit()
    assert r.run("fake") is Health.OK
    curriculum = (FIXTURES / "curriculum" / "overview.html").read_text(encoding="utf-8")
    menus = json.loads((FIXTURES / "mensa" / "menus.json").read_text(encoding="utf-8"))
    with Session(r.engine) as s:
        s.add(
            StoredFact(
                key="curriculum", value=parse_curriculum(curriculum).to_json(), updated_at=NOW
            )
        )
        s.add(
            StoredFact(key="mensa", value=[m.to_json() for m in parse_menus(menus)], updated_at=NOW)
        )
        s.add(PlanItem(title="Drachenkunde 1", course_type="VL", term="2031S"))
        s.add(StudySession(course_key=KEY, started_at=to_db(NOW - timedelta(hours=3))))
        s.add(
            StudySession(
                note="Wiederholung",
                started_at=to_db(NOW - timedelta(days=1, hours=2)),
                ended_at=to_db(NOW - timedelta(days=1)),
            )
        )
        s.commit()
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    runtime = Runtime(r.engine, r, settings, now=lambda: NOW, chat_key=lambda: None)
    client = TestClient(create_app(runtime))
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    setattr(client, "engine", r.engine)  # noqa: B010 - for engine_of
    return client


def engine_of(client: TestClient) -> Engine:
    engine = getattr(client, "engine")  # noqa: B009 - set by the api fixture
    assert isinstance(engine, Engine)
    return engine


def app_of(client: TestClient) -> FastAPI:
    assert isinstance(client.app, FastAPI)
    return client.app


PARITY = [
    ("today", {}, "/api/today"),
    ("week", {"start": "2030-10-09"}, "/api/week?start=2030-10-09"),
    ("deadlines", {"include_done": True}, "/api/deadlines?include_done=true"),
    ("exams", {"past": True}, "/api/exams?past=true"),
    ("grades", {}, "/api/grades"),
    ("study_progress", {}, "/api/progress"),
    ("courses", {"term": "2030W"}, "/api/courses?term=2030W"),
    ("course", {"key": KEY}, f"/api/courses/{KEY}"),
    ("whats_new", {"limit": 5}, "/api/news?limit=5"),
    ("search", {"q": "Beispiele"}, "/api/search?q=Beispiele"),
    ("mensa", {}, "/api/mensa"),
    ("study_plan", {}, "/api/planner"),
    ("study_time", {}, "/api/timer"),
    ("rooms", {"q": "HS 1"}, "/api/rooms/lookup?q=HS%201"),
    ("sync_status", {}, "/api/connectors"),
]


@pytest.mark.parametrize(("name", "args", "path"), PARITY, ids=[p[0] for p in PARITY])
def test_every_tool_returns_what_its_endpoint_returns(
    api: TestClient, name: str, args: dict[str, Any], path: str
) -> None:
    response = api.get(path)
    assert response.status_code == 200
    result = tools.run_tool(app_of(api), name, args)
    assert not result.is_error, result.content
    assert response.json()  # seeded: never an empty answer
    assert json.loads(result.content) == response.json()


def test_parity_covers_every_tool() -> None:
    assert sorted(p[0] for p in PARITY) == sorted(tools.LABELS)


def test_tool_arguments_mirror_the_endpoint_parameters(api: TestClient) -> None:
    for tool in tools._TOOLS:
        route = tools._route(app_of(api), tool.path)
        assert set(inspect.signature(route.endpoint).parameters) == set(tool.args.model_fields)
        # auth sits in the route's dependencies; the handler itself gets nothing injected
        assert [d.call.__name__ for d in route.dependant.dependencies] == ["require_login"]  # type: ignore[union-attr]


def test_definitions_are_api_tools() -> None:
    assert len(tools.TOOLS) == 15
    assert [t["name"] for t in tools.TOOLS] == list(tools.LABELS)
    assert list(tools.LABELS.values()) == [
        "Today",
        "Week",
        "Deadlines",
        "Exams",
        "Grades",
        "Study progress",
        "Courses",
        "Course",
        "What's new",
        "Search",
        "Mensa",
        "Study plan",
        "Study time",
        "Rooms",
        "Sync status",
    ]
    for t in tools.TOOLS:
        assert set(t) == {"name", "description", "input_schema", "eager_input_streaming"}
        assert t["eager_input_streaming"] is True and t["description"]
        schema = t["input_schema"]
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        assert isinstance(schema["properties"], dict)
    course = next(t for t in tools.TOOLS if t["name"] == "course")["input_schema"]
    assert course["required"] == ["key"]


@pytest.mark.parametrize(
    ("name", "raw", "expected"),
    [
        ("course", {"key": "../settings"}, "key"),
        ("course", {}, "key"),
        ("today", {"extra": 1}, "extra"),
        ("today", "not an object", "input"),
        ("whats_new", {"limit": 500}, "limit"),
        ("search", {"q": ""}, "q"),
        ("courses", {"term": "' OR 1=1"}, "term"),
        ("week", {"start": "next monday"}, "start"),
    ],
)
def test_invalid_input_is_an_error_that_names_the_problem(
    api: TestClient, name: str, raw: object, expected: str
) -> None:
    result = tools.run_tool(app_of(api), name, raw)
    assert result.is_error
    assert result.content.startswith(f"Invalid input for {name}: ") and expected in result.content


def test_unknown_tool_is_an_error(api: TestClient) -> None:
    result = tools.run_tool(app_of(api), "settings", {})
    assert result.is_error and "'settings'" in result.content and "today" in result.content


def test_a_404_from_the_handler_is_an_error_for_the_model(api: TestClient) -> None:
    result = tools.run_tool(app_of(api), "course", {"key": "2030W-000.000"})
    assert result == tools.ToolResult("Course: no such course (HTTP 404).", True)


def test_a_crashing_handler_is_an_error_without_details(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom() -> None:
        raise RuntimeError("Klausur Beispiele at HS 1")

    monkeypatch.setattr(tools, "_route", lambda app, path: SimpleNamespace(endpoint=boom))
    result = tools.run_tool(app_of(api), "today", {})
    assert result == tools.ToolResult("Today failed with an internal error.", True)
    assert "Klausur" not in caplog.text and "RuntimeError" in caplog.text


def test_long_results_are_truncated_with_a_marker(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    full = tools.run_tool(app_of(api), "course", {"key": KEY})
    assert len(full.content) <= tools.MAX_CHARS and "(truncated)" not in full.content
    monkeypatch.setattr(tools, "MAX_CHARS", 300)
    cut = tools.run_tool(app_of(api), "course", {"key": KEY})
    assert not cut.is_error
    assert len(cut.content) == 300 and cut.content.endswith("…(truncated)")
    assert cut.content.removesuffix(tools.TRUNCATED) == full.content[: 300 - len(tools.TRUNCATED)]


def test_no_tool_changes_the_database(api: TestClient) -> None:
    """The chat only reads: "last visit" and every other stored value stay as they were."""

    def snapshot() -> list[tuple[str, str]]:
        with Session(engine_of(api)) as s:
            return sorted((r.key, r.value) for r in s.exec(select(AppState)).all())

    before = snapshot()
    assert any(key == "last_visit_at" for key, _ in before)
    for name, args, _ in PARITY:
        result = tools.run_tool(app_of(api), name, args)
        assert not result.is_error, result.content
    assert snapshot() == before
    # the page itself still moves "last visit" forward
    assert api.post("/api/visit", json={}).status_code == 204
    assert snapshot() != before

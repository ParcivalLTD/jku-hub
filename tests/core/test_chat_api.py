"""Chat endpoints without a model call (backend/api/chat.py): status, threads, delete."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import keyring
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session

from backend.ai import store
from backend.ai.store import Usage
from backend.api import security
from backend.api.app import Runtime, create_app
from backend.api.chat import SETUP
from backend.connectors.base import SyncResult
from backend.core.config import Settings
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)  # 10:00 in Vienna


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


@dataclass
class Env:
    client: TestClient
    engine: Engine
    key: list[str | None]


@pytest.fixture
def env(tmp_path: Path) -> Env:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult()))
    key: list[str | None] = [None]
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    runtime = Runtime(r.engine, r, settings, now=lambda: NOW, chat_key=lambda: key[0])
    client = TestClient(create_app(runtime))
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return Env(client, r.engine, key)


def seed_thread(engine: Engine) -> int:
    with Session(engine) as s:
        thread = store.create_thread(s, "Was steht an?", now=NOW)
        assert thread.id is not None
        blocks = [{"type": "text", "text": "Was steht an?"}]
        store.add_question(s, thread.id, "Was steht an?", blocks, now=NOW)
        answer = [{"type": "text", "text": "Nichts."}]
        store.add_round(
            s,
            thread.id,
            answer,
            "Nichts.",
            [],
            None,
            "m",
            Usage(10, 2, 3, 4),
            None,
            ends=True,
            now=NOW,
        )
        return thread.id


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/chat"),
        ("GET", "/api/chat/threads"),
        ("GET", "/api/chat/threads/1"),
        ("DELETE", "/api/chat/threads/1"),
    ],
)
def test_chat_needs_a_login(env: Env, method: str, path: str) -> None:
    seed_thread(env.engine)
    env.client.cookies.clear()
    response = env.client.request(method, path, json={} if method != "GET" else None)
    assert response.status_code == 401


def test_status_without_a_key(env: Env) -> None:
    assert env.client.get("/api/chat").json() == {
        "enabled": False,
        "model": Settings().chat_model,
        "setup": SETUP,
        "usage_month": {
            "answers": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
        },
    }
    assert SETUP.startswith("Run jku-hub set-anthropic-key")


def test_status_with_a_key_and_usage(env: Env) -> None:
    env.key[0] = "sk-ant-test"
    seed_thread(env.engine)
    body = env.client.get("/api/chat").json()
    assert body["enabled"] is True and body["setup"] is None
    assert body["usage_month"] == {
        "answers": 1,
        "input_tokens": 10,
        "output_tokens": 2,
        "cache_read_tokens": 3,
        "cache_write_tokens": 4,
    }
    assert "sk-ant" not in str(body)


def test_list_view_and_delete(env: Env) -> None:
    tid = seed_thread(env.engine)
    assert env.client.get("/api/chat/threads").json() == [
        {"id": tid, "title": "Was steht an?", "updated_at": "2030-10-07T10:00:00+02:00"}
    ]
    assert env.client.get(f"/api/chat/threads/{tid}").json() == {
        "id": tid,
        "title": "Was steht an?",
        "turns": [
            {"role": "user", "text": "Was steht an?", "at": "2030-10-07T10:00:00+02:00"},
            {
                "role": "assistant",
                "text": "Nichts.",
                "tools": [],
                "notice": None,
                "at": "2030-10-07T10:00:00+02:00",
            },
        ],
    }
    assert env.client.get("/api/chat/threads/999").status_code == 404
    assert env.client.request("DELETE", f"/api/chat/threads/{tid}", json={}).status_code == 204
    assert env.client.get(f"/api/chat/threads/{tid}").status_code == 404
    assert env.client.get("/api/chat/threads").json() == []
    response = env.client.request("DELETE", f"/api/chat/threads/{tid}", json={})
    assert response.status_code == 404
    assert env.client.get("/api/chat").json()["usage_month"]["answers"] == 1

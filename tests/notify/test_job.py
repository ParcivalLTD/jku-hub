"""Glue (backend/notify/job.py) and the test-message endpoint. No network: httpx.MockTransport."""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from backend.api import security
from backend.api.app import Runtime, create_app
from backend.connectors.base import SyncResult
from backend.core.config import Settings
from backend.core.db import make_engine
from backend.core.models import Change
from backend.core.secrets import set_credential
from backend.notify.job import TOKEN_KEY, Notifier
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner

NOW = datetime(2030, 10, 9, 8, 0, tzinfo=UTC)
URL = "https://ntfy.example.org/jkuhub-Zq8topic"
TOKEN = "tk_Secret9value"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


class Ntfy:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)


def grade_change(engine: Any, at: datetime) -> None:
    with Session(engine) as s:
        s.add(
            Change(
                kind="added",
                item_type="grade",
                item_id=1,
                title="Drachenkunde 1",
                detected_at=at,
                new={"grade": "sehr gut"},
            )
        )
        s.commit()


def test_run_without_url_does_nothing(tmp_path: Path) -> None:
    server = Ntfy()
    n = Notifier(make_engine(tmp_path / "a.sqlite3"), Settings(), transport=server.transport())
    assert n.run() is None
    assert server.requests == []


def test_run_baselines_then_sends_with_token(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "a.sqlite3")
    server = Ntfy()
    clock = {"now": NOW}
    n = Notifier(
        engine,
        Settings(ntfy_url=URL),
        transport=server.transport(),
        token=lambda: TOKEN,
        now=lambda: clock["now"],
    )
    grade_change(engine, NOW - timedelta(hours=1))
    first = n.run()
    assert first is not None and first.baseline and server.requests == []  # never floods
    grade_change(engine, NOW + timedelta(minutes=5))
    clock["now"] = NOW + timedelta(minutes=10)
    second = n.run()
    assert second is not None and second.sent == 1
    [request] = server.requests
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert "Drachenkunde" not in request.content.decode() + str(request.headers)  # details off
    assert n.run() is not None and len(server.requests) == 1  # sent once


def test_run_never_raises(tmp_path: Path) -> None:
    def broken() -> str:
        raise RuntimeError("keyring is locked")

    n = Notifier(make_engine(tmp_path / "a.sqlite3"), Settings(ntfy_url=URL), token=broken)
    assert n.run() is None


# -- the endpoint ----------------------------------------------------------------------------


def app_with(tmp_path: Path, server: Ntfy, **settings: Any) -> tuple[TestClient, list[int]]:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult()))
    calls: list[int] = []
    rt = Runtime(
        r.engine,
        r,
        Settings(scheduler=False, allowed_hosts=["testserver"], **settings),
        now=lambda: NOW,
        notify_transport=server.transport(),
        after_sync=lambda: calls.append(1),
    )
    client = TestClient(create_app(rt))
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return client, calls


def test_test_message_not_configured(tmp_path: Path) -> None:
    server = Ntfy()
    client, _ = app_with(tmp_path, server)
    assert client.post("/api/notifications/test", json={}).status_code == 409
    assert server.requests == []


def test_test_message_is_sent_with_the_stored_token(tmp_path: Path) -> None:
    server = Ntfy()
    client, _ = app_with(tmp_path, server, ntfy_url=URL)
    set_credential(TOKEN_KEY, TOKEN)
    assert client.post("/api/notifications/test", json={}).status_code == 204
    [request] = server.requests
    assert str(request.url) == URL
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert "Test message" in request.content.decode()


def test_test_message_error_is_safe(tmp_path: Path) -> None:
    server = Ntfy(status=403)
    client, _ = app_with(tmp_path, server, ntfy_url=URL)
    set_credential(TOKEN_KEY, TOKEN)
    r = client.post("/api/notifications/test", json={})
    assert r.status_code == 502
    assert "403" in r.json()["detail"]
    assert TOKEN not in r.text and "Zq8topic" not in r.text


def test_test_message_refuses_public_ntfy(tmp_path: Path) -> None:
    server = Ntfy()
    client, _ = app_with(tmp_path, server, ntfy_url="https://ntfy.sh/jkuhub-x")
    r = client.post("/api/notifications/test", json={})
    assert r.status_code == 502
    assert "third party" in r.json()["detail"]
    assert server.requests == []


def test_test_message_needs_login(tmp_path: Path) -> None:
    server = Ntfy()
    client, _ = app_with(tmp_path, server, ntfy_url=URL)
    client.cookies.clear()
    assert client.post("/api/notifications/test", json={}).status_code == 401
    assert server.requests == []


def test_manual_sync_runs_notifications_afterwards(tmp_path: Path) -> None:
    client, calls = app_with(tmp_path, Ntfy())
    assert client.post("/api/sync", json={}).status_code == 202
    for _ in range(100):
        if calls:
            break
        time.sleep(0.05)
    assert calls == [1]


# -- the schedule (backend/cli.schedule_jobs) -------------------------------------------------


class CountingNotifier:
    def __init__(self) -> None:
        self.runs = 0

    def run(self) -> None:
        self.runs += 1


def test_schedule_notifies_after_each_sync_and_every_ten_minutes(tmp_path: Path) -> None:
    from apscheduler.schedulers.background import BackgroundScheduler

    from backend.cli import schedule_jobs

    connector = FakeConnector(SyncResult())
    r = runner(tmp_path, connector)
    notifier = CountingNotifier()
    scheduler = BackgroundScheduler(timezone="UTC")  # never started: nothing runs by itself
    schedule_jobs(scheduler, r, cast(Any, notifier), Settings(ntfy_url=URL), NOW)
    jobs = {j.id: j for j in scheduler.get_jobs()}
    assert set(jobs) == {"fake", "notifications"}
    assert jobs["notifications"].trigger.interval == timedelta(minutes=10)
    jobs["fake"].func(*jobs["fake"].args)
    assert connector.calls == 1 and notifier.runs == 1

    quiet = BackgroundScheduler(timezone="UTC")
    schedule_jobs(quiet, r, cast(Any, notifier), Settings(), NOW)
    assert [j.id for j in quiet.get_jobs()] == ["fake"]

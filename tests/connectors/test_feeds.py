"""Calendar links are found by the app itself once the owner is logged in (bug of 2026-11-30)."""

from __future__ import annotations

from collections.abc import Iterator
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
from backend.connectors.base import Health
from backend.connectors.kusss.connector import KusssIcalConnector
from backend.connectors.moodle.connector import MoodleIcalConnector
from backend.core.config import Settings
from backend.core.models import ConnectorState
from backend.core.secrets import get_json, put_json
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import JSON, PASSWORD, FakeAuth, _feed, runner, state

KUSSS_LINK = "https://www.kusss.jku.at/kusss/published-calendar.action?token=SECRETTOKEN&lang=de"
MOODLE_LINK = (
    "https://moodle.jku.at/calendar/export_execute.php?userid=1&authtoken=SECRETAUTH"
    "&preset_what=all&preset_time=recentupcoming"
)
LOGGED_IN = '"sesskey":"k1" <a href="https://moodle.jku.at/login/logout.php?sesskey=k1">'
IDP = {"location": "https://shibboleth.im.jku.at/idp/x"}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


class Site:
    def __init__(self, page: str | None = None, logged_in: bool = True) -> None:
        self.page = page
        self.logged_in = logged_in
        self.requests: list[tuple[str, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append((request.method, path))
        if path.endswith("published-calendar.action"):
            return httpx.Response(200, text=_feed("Title / Lecturer / (123456/2030W)"))
        if path.endswith("export_execute.php"):
            fixture = Path(__file__).parents[1] / "fixtures" / "moodle" / "export.ics"
            return httpx.Response(200, text=fixture.read_text(encoding="utf-8"))
        if not self.logged_in:
            if "kusss" in request.url.host:
                return httpx.Response(302, headers=IDP)
            return httpx.Response(200, text='"sesskey":"guest"')
        if request.method == "POST":
            return httpx.Response(303, headers={"location": MOODLE_LINK})
        if "kusss" in request.url.host:
            link = KUSSS_LINK.replace("&", "&amp;")
            return httpx.Response(200, text=self.page or f'<input value="{link}">')
        return httpx.Response(200, text=LOGGED_IN)


def test_kusss_link_is_found_stored_and_used_without_changing_anything(tmp_path: Path) -> None:
    site = Site()
    r = runner(tmp_path, KusssIcalConnector(), handler=site)
    assert r.run("kusss-ical") is Health.OK, state(r, "kusss-ical").last_error
    assert get_json("kusss-ical-urls") == [KUSSS_LINK]
    assert {m for m, _ in site.requests} == {"GET"}  # never creates or resets a link
    assert r.run("kusss-ical") is Health.OK
    assert sum(p.endswith("ical-multi-form-sz.action") for _, p in site.requests) == 1


def test_moodle_link_is_found_stored_and_used(tmp_path: Path) -> None:
    site = Site()
    r = runner(tmp_path, MoodleIcalConnector(), handler=site)
    assert r.run("moodle-ical") is Health.OK, state(r, "moodle-ical").last_error
    assert get_json("moodle-ical-url") == MOODLE_LINK
    assert r.run("moodle-ical") is Health.OK
    assert sum(m == "POST" for m, _ in site.requests) == 1


def test_missing_kusss_link_tells_what_to_do_instead_of_asking_for_a_login(tmp_path: Path) -> None:
    r = runner(tmp_path, KusssIcalConnector(), handler=Site(page="<p>no link here</p>"))
    assert r.run("kusss-ical") is Health.DEGRADED
    assert "Terminexport" in (state(r, "kusss-ical").last_error or "")
    assert get_json("kusss-ical-urls") is None


@pytest.mark.parametrize(
    "connector", [KusssIcalConnector(), MoodleIcalConnector()], ids=["kusss", "moodle"]
)
def test_login_is_only_asked_for_when_it_is_really_needed(tmp_path: Path, connector: Any) -> None:
    r = runner(tmp_path, connector, handler=Site(logged_in=False))
    assert r.run(connector.name) is Health.AUTH_REQUIRED
    assert get_json("kusss-ical-urls") is None and get_json("moodle-ical-url") is None


def test_stored_links_need_no_login_at_all(tmp_path: Path) -> None:
    put_json("kusss-ical-urls", [KUSSS_LINK])
    put_json("moodle-ical-url", MOODLE_LINK)
    site = Site(logged_in=False)
    r = runner(tmp_path, KusssIcalConnector(), MoodleIcalConnector(), handler=site)
    assert r.run("kusss-ical") is Health.OK and r.run("moodle-ical") is Health.OK
    assert len(site.requests) == 2


def test_links_never_reach_the_database_or_errors(tmp_path: Path) -> None:
    r = runner(tmp_path, KusssIcalConnector(), MoodleIcalConnector(), handler=Site())
    r.run("kusss-ical")
    r.run("moodle-ical")
    r.engine.dispose()
    data = b"".join(f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())
    assert b"SECRETTOKEN" not in data and b"SECRETAUTH" not in data


def test_login_from_the_app_also_retries_the_calendars(tmp_path: Path) -> None:
    security.set_ui_password(PASSWORD)
    site = Site(logged_in=False)

    class Auth(FakeAuth):
        def login(self, *, headed: bool, timeout_s: float | None = None) -> list[str]:
            site.logged_in = True
            return super().login(headed=headed, timeout_s=timeout_s)

    r = runner(tmp_path, KusssIcalConnector(), MoodleIcalConnector(), auth=Auth(), handler=site)
    r.run("kusss-ical")
    r.run("moodle-ical")
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings)))
    client.post("/api/login", json={"password": PASSWORD})
    assert client.post("/api/auth/relogin", headers=JSON).status_code == 202
    import time

    for _ in range(100):
        with Session(r.engine) as s:
            found = [s.get(ConnectorState, n) for n in ("kusss-ical", "moodle-ical")]
        if all(x is not None and x.health == "ok" for x in found):
            break
        time.sleep(0.05)
    assert [x.health for x in found if x] == ["ok", "ok"]
    assert SessionStore().exists()

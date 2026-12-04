"""Allow-list and polite client: nothing unexpected may leave the machine."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.connectors.base import AuthRequired, Unavailable
from backend.core import policy
from backend.core.http import PoliteClient
from backend.core.rawstore import RawStore

FN = "core_calendar_get_action_events_by_timesort"
AJAX = f"https://moodle.jku.at/lib/ajax/service.php?sesskey=x&info={FN}"
KUSSS = "https://www.kusss.jku.at/kusss"

ALLOWED: list[tuple[str, str, Any]] = [
    ("GET", f"{KUSSS}/published-calendar.action?token=t&lang=de", None),
    ("GET", f"{KUSSS}/ical-multi-form-sz.action", None),
    ("GET", "https://my.jku.at/api2/calendar/cockpit/kusss/calendar?fromDate=a", None),
    ("GET", "https://my.jku.at/api2/messages?page=0", None),
    ("GET", "https://moodle.jku.at/my/", None),
    ("POST", AJAX, [{"index": 0, "methodname": FN, "args": {}}]),
    ("POST", "https://my.jku.at/api2/exam/subject/curricula/my", {}),
]
REFUSED: list[tuple[str, str, Any]] = [
    ("GET", f"{KUSSS}/disenroll-study.action", None),
    ("GET", f"{KUSSS}/logout-confirm.action", None),
    ("GET", f"{KUSSS}/some-unknown-page.action", None),
    ("POST", f"{KUSSS}/examinationreg.action", {"token": "x"}),
    ("POST", f"{KUSSS}/examinationregunreg.action", {"token": "x"}),
    ("POST", f"{KUSSS}/ical-multi-form-sz.action", {"doDelete": "1"}),
    ("POST", f"{KUSSS}/ical-multi-form-sz.action", {"doCreate": "1"}),
    ("PUT", "https://my.jku.at/api2/messages/read", {}),
    ("GET", "https://my.jku.at/api2/student/../messages/count", None),
    ("POST", "https://my.jku.at/api2/exam/subject/curricula/my", {"x": 1}),
    ("GET", "https://moodle.jku.at/mod/assign/view.php?id=1", None),
    ("GET", "https://moodle.jku.at/course/view.php?id=1", None),
    ("GET", "https://moodle.jku.at/login/logout.php?sesskey=x", None),
    ("POST", AJAX, [{"methodname": "core_message_mark_all_notifications_as_read", "args": {}}]),
    ("POST", AJAX, [{"methodname": FN}, {"methodname": "core_course_set_favourite_courses"}]),
    ("POST", AJAX, []),
    ("POST", AJAX, None),
    ("GET", "https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO", None),
    ("GET", "http://moodle.jku.at/my/", None),
    ("GET", "https://moodle.jku.at.evil.example/my/", None),
    ("GET", "https://example.org/", None),
]


@pytest.mark.parametrize(("method", "url", "body"), ALLOWED)
def test_allowed(method: str, url: str, body: Any) -> None:
    policy.check(method, url, body)


@pytest.mark.parametrize(("method", "url", "body"), REFUSED)
def test_refused(method: str, url: str, body: Any) -> None:
    with pytest.raises(policy.ForbiddenRequest):
        policy.check(method, url, body)


class Server:
    """Mock transport that records every request that is actually sent."""

    def __init__(self, reply: Callable[[], httpx.Response]) -> None:
        self.reply = reply
        self.hosts: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.hosts.append(request.url.host)
        return self.reply()


def _client(server: Server, **kw: Any) -> PoliteClient:
    transport = httpx.MockTransport(server)
    return PoliteClient(
        transport=transport, min_interval_s=0, jitter_s=0, sleep=lambda _: None, **kw
    )


def _get(c: PoliteClient, url: str = "https://moodle.jku.at/my/") -> httpx.Response:
    return c.get(url, connector="t", endpoint="e")


def test_refused_request_is_never_sent() -> None:
    server = Server(lambda: httpx.Response(200))
    with pytest.raises(policy.ForbiddenRequest):
        _get(_client(server), f"{KUSSS}/disenroll-study.action")
    assert server.hosts == []


def test_redirect_to_idp_means_auth_required_and_is_not_followed() -> None:
    server = Server(
        lambda: httpx.Response(302, headers={"location": "https://shibboleth.im.jku.at/idp/x"})
    )
    with pytest.raises(AuthRequired):
        _get(_client(server))
    assert server.hosts == ["moodle.jku.at"]


def test_redirect_to_unlisted_page_is_refused() -> None:
    server = Server(lambda: httpx.Response(302, headers={"location": "/mod/quiz/startattempt.php"}))
    with pytest.raises(policy.ForbiddenRequest):
        _get(_client(server))
    assert len(server.hosts) == 1


def test_retries_then_unavailable() -> None:
    server = Server(lambda: httpx.Response(503))
    with pytest.raises(Unavailable):
        _get(_client(server, max_retries=2))
    assert len(server.hosts) == 3


def test_client_errors_are_not_retried() -> None:
    server = Server(lambda: httpx.Response(404))
    assert _get(_client(server)).status_code == 404
    assert len(server.hosts) == 1


def test_urls_with_tokens_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    server = Server(lambda: httpx.Response(200, text="BEGIN:VCALENDAR"))
    _get(_client(server), f"{KUSSS}/published-calendar.action?token=SECRET123&lang=de")
    assert "SECRET123" not in caplog.text


def test_raw_store_redacts_and_rotates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("backend.core.rawstore.get_pii_terms", lambda: {"Erika Musterfrau"})
    store = RawStore(tmp_path, keep=2)
    html = (
        '<script>M.cfg={"sesskey":"AbC123xyz"}</script>'
        '<a href="https://x/y?token=FEEDTOKEN99">k01234567 Erika Musterfrau</a>'
    )
    for _ in range(4):
        store.save("moodle", "my", html, "text/html")
    files = list((tmp_path / "moodle" / "my").iterdir())
    assert len(files) == 2
    text = files[0].read_text(encoding="utf-8")
    for secret in ("AbC123xyz", "FEEDTOKEN99", "k01234567", "Musterfrau"):
        assert secret not in text


def test_every_request_asks_for_german_including_after_a_redirect() -> None:
    """Without it myJKU answers in English, so titles no longer match the curriculum."""
    languages: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        languages.append(request.headers.get("accept-language"))
        if len(languages) == 1:
            return httpx.Response(302, headers={"location": "https://moodle.jku.at/my/index.php"})
        return httpx.Response(200)

    c = PoliteClient(transport=httpx.MockTransport(handler), min_interval_s=0, jitter_s=0)
    _get(c)
    c.post(AJAX, connector="t", endpoint="e", json=[{"methodname": FN, "args": {}}])
    assert languages == ["de-AT,de;q=0.9"] * 3

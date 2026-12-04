"""Login loop, lockout protection and cookie scoping (no browser, no network)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import keyring
import pytest
from keyring.backend import KeyringBackend

from backend.auth import engine as engine_mod
from backend.auth.engine import AuthEngine, LoginFailed, shows_password_form, wait_for_login
from backend.auth.session import AutoLoginGuard, SessionStore
from backend.core.secrets import set_credential

FORM = '<input name="Ecom_User_ID"><input name="Ecom_Password">'
LOGGED_IN = '<a href="https://moodle.jku.at/login/logout.php?sesskey=x">'
NETIQ = "https://access.jku.at/nidp/saml2/sso"
MOODLE = "https://moodle.jku.at/my/"


class MemoryKeyring(KeyringBackend):
    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self.data: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.data.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.data[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self.data.pop((service, username), None)


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Never touch the real keyring or data dir."""
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


class FakePage:
    """Plays back (url, html) steps; each wait advances the fake clock by 0.5 s."""

    def __init__(self, steps: list[tuple[str, str]]) -> None:
        self.steps = steps
        self.i = 0
        self.now = 0.0

    @property
    def url(self) -> str:
        return self.steps[min(self.i, len(self.steps) - 1)][0]

    def content(self) -> str:
        return self.steps[min(self.i, len(self.steps) - 1)][1]

    def wait_for_timeout(self, timeout: float) -> None:
        self.now += timeout / 1000
        self.i += 1


def _run(page: FakePage, submits: list[int] | None, timeout_s: float = 60) -> None:
    submit = None if submits is None else (lambda: submits.append(1))
    wait_for_login(page, submit=submit, timeout_s=timeout_s, clock=lambda: page.now)


def test_successful_login_submits_exactly_once() -> None:
    submits: list[int] = []
    _run(FakePage([(NETIQ, ""), (NETIQ, FORM), (NETIQ, FORM), (MOODLE, LOGGED_IN)]), submits)
    assert submits == [1]


def test_rejected_password_is_submitted_once_and_fails() -> None:
    submits: list[int] = []
    with pytest.raises(LoginFailed, match="rejected"):
        _run(FakePage([(NETIQ, FORM)]), submits)
    assert submits == [1]


def test_guest_dashboard_is_not_a_login() -> None:
    with pytest.raises(LoginFailed, match="unexpected page"):
        _run(FakePage([(MOODLE, '"sesskey":"guest"')]), [])


def test_manual_login_never_types_anything() -> None:
    _run(FakePage([(NETIQ, FORM), (NETIQ, FORM), (MOODLE, LOGGED_IN)]), None)


@pytest.mark.parametrize(
    "url",
    ["https://access.jku.at.evil.example/x", "http://access.jku.at/x", "https://moodle.jku.at/x"],
)
def test_password_form_only_counts_on_the_real_https_host(url: str) -> None:
    assert not shows_password_form(url, FORM)
    assert shows_password_form(NETIQ, FORM)


def _engine(
    monkeypatch: pytest.MonkeyPatch, outcome: Exception | None
) -> tuple[AuthEngine, list[int]]:
    set_credential(engine_mod.USERNAME_KEY, "k01234567")
    set_credential(engine_mod.PASSWORD_KEY, "pw")
    guard = AutoLoginGuard()
    eng = AuthEngine(SessionStore(), guard)
    runs: list[int] = []

    def fake_run(headed: bool, timeout_s: float) -> list[str]:
        runs.append(1)
        if not headed:
            guard.begin()  # what _submit does right before typing the password
        if outcome:
            raise outcome
        return ["moodle"]

    monkeypatch.setattr(eng, "_run", fake_run)
    return eng, runs


def test_failed_automatic_login_blocks_every_further_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eng, runs = _engine(monkeypatch, LoginFailed("JKU rejected the stored username or password"))
    for _ in range(3):
        with pytest.raises(LoginFailed):
            eng.login(headed=False)
    assert runs == [1]
    assert "rejected" in (AutoLoginGuard().blocked_reason() or "")


def test_crash_during_login_also_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, runs = _engine(monkeypatch, RuntimeError("crash"))
    with pytest.raises(RuntimeError):
        eng.login(headed=False)
    with pytest.raises(LoginFailed, match="paused"):
        eng.login(headed=False)
    assert runs == [1]


def test_manual_login_lifts_the_block(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, _ = _engine(monkeypatch, None)
    AutoLoginGuard().failed("x")
    eng.login(headed=True)
    assert AutoLoginGuard().blocked_reason() is None


def test_no_credentials_means_no_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    eng = AuthEngine(SessionStore(), AutoLoginGuard())
    monkeypatch.setattr(eng, "_run", lambda *a: pytest.fail("browser started"))
    with pytest.raises(LoginFailed, match="no JKU credentials"):
        eng.login(headed=False)


def test_idp_cookies_are_not_kept_and_rotation_is_saved() -> None:
    store = SessionStore()
    base = {"path": "/", "value": "v"}
    store.save(
        {
            "cookies": [
                {"name": "idp", "domain": "shibboleth.im.jku.at", **base},
                {"name": "netiq", "domain": ".access.jku.at", **base},
                {"name": "MoodleSession", "domain": "moodle.jku.at", **base},
            ]
        }
    )
    jar = store.cookies()
    assert [c.name for c in jar.jar] == ["MoodleSession"]
    jar.set("MoodleSession", "rotated", domain="moodle.jku.at", path="/")
    store.update(jar)
    assert store.cookies().get("MoodleSession", domain="moodle.jku.at") == "rotated"


def test_blocked_reason_stays_the_same_however_often_it_is_hit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eng, _ = _engine(monkeypatch, LoginFailed("JKU rejected the stored username or password"))
    for _ in range(4):
        with pytest.raises(LoginFailed):
            eng.login(headed=False)
    assert AutoLoginGuard().blocked_reason() == "JKU rejected the stored username or password"

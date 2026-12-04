"""Running on a server or in a container: background logins, the key file, the host check."""

from __future__ import annotations

import sys
import time
from collections.abc import Iterator
from pathlib import Path

import keyring
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend import cli
from backend.api import security
from backend.api.app import Runtime, create_app
from backend.auth import engine as engine_mod
from backend.auth.engine import AuthEngine, LoginFailed
from backend.auth.session import AutoLoginGuard, SessionStore
from backend.connectors.base import AuthRequired
from backend.core import secrets
from backend.core.config import Settings
from tests.core.test_auth import MemoryKeyring, _engine
from tests.core.test_runner_api import JSON, PASSWORD, FakeAuth, FakeConnector, runner


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("JKU_HUB_MASTER_KEY_FILE", raising=False)
    monkeypatch.delenv("JKU_HUB_HEADLESS", raising=False)
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


# -- a login the owner asked for, without a window ----------------------------------------------


def test_owner_requested_login_runs_once_despite_a_block(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, runs = _engine(monkeypatch, None)
    AutoLoginGuard().failed("JKU rejected the stored username or password")
    with pytest.raises(LoginFailed, match="paused"):
        eng.login(headed=False)  # the scheduler still may not
    assert runs == []
    assert eng.login(headed=False, owner_requested=True) == ["moodle"]
    assert runs == [1] and AutoLoginGuard().blocked_reason() is None


def test_a_failed_owner_requested_login_blocks_again(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, runs = _engine(monkeypatch, LoginFailed("JKU rejected the stored username or password"))
    with pytest.raises(LoginFailed):
        eng.login(headed=False, owner_requested=True)
    assert "rejected" in (AutoLoginGuard().blocked_reason() or "")
    with pytest.raises(LoginFailed, match="paused"):
        eng.login(headed=False)
    assert runs == [1]


def test_owner_requested_login_still_needs_stored_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eng = AuthEngine(SessionStore(), AutoLoginGuard())
    monkeypatch.setattr(eng, "_run", lambda *a: pytest.fail("browser started"))
    with pytest.raises(LoginFailed, match="no JKU credentials"):
        eng.login(headed=False, owner_requested=True)


def _relogin(tmp_path: Path, headless: bool) -> FakeAuth:
    security.set_ui_password(PASSWORD)
    auth = FakeAuth()
    r = runner(tmp_path, FakeConnector(AuthRequired("expired"), "s", needs_session=True), auth=auth)
    settings = Settings(scheduler=False, allowed_hosts=["testserver"], headless=headless)
    client = TestClient(create_app(Runtime(r.engine, r, settings)))
    client.post("/api/login", json={"password": PASSWORD})
    assert client.post("/api/auth/relogin", headers=JSON).status_code == 202
    for _ in range(100):
        if auth.calls:
            break
        time.sleep(0.02)
    return auth


def test_ui_login_on_a_server_runs_in_the_background(tmp_path: Path) -> None:
    assert _relogin(tmp_path, headless=True).calls[0] == (False, True)


def test_ui_login_on_the_laptop_opens_the_window(tmp_path: Path) -> None:
    assert _relogin(tmp_path, headless=False).calls[0] == (True, False)


def test_cli_login_on_a_server_runs_in_the_background(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[bool, bool]] = []

    def fake_login(self: AuthEngine, *, headed: bool, owner_requested: bool = False) -> list[str]:
        calls.append((headed, owner_requested))
        return ["moodle"]

    monkeypatch.setattr(AuthEngine, "login", fake_login)
    monkeypatch.setenv("JKU_HUB_HEADLESS", "true")
    monkeypatch.setattr(sys, "argv", ["jku-hub", "login"])
    cli.main()
    monkeypatch.delenv("JKU_HUB_HEADLESS")
    monkeypatch.setattr(sys, "argv", ["jku-hub", "login"])
    cli.main()
    monkeypatch.setattr(sys, "argv", ["jku-hub", "login", "--unattended"])
    cli.main()
    assert calls == [(False, True), (True, False), (False, True)]


# -- the key file -----------------------------------------------------------------------------


def test_missing_key_file_stops_every_command_with_a_clear_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "nope.key"
    monkeypatch.setenv("JKU_HUB_MASTER_KEY_FILE", str(missing))
    monkeypatch.setattr(sys, "argv", ["jku-hub", "serve"])
    with pytest.raises(SystemExit) as stop:
        cli.main()
    message = str(stop.value)
    assert str(missing) in message and "new-master-key" in message
    assert "Traceback" not in capsys.readouterr().err


def test_a_key_file_without_a_key_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = tmp_path / "bad.key"
    bad.write_text("not a key\n")
    monkeypatch.setenv("JKU_HUB_MASTER_KEY_FILE", str(bad))
    with pytest.raises(secrets.MasterKeyError, match="does not hold a key"):
        secrets.check_master_key()
    with pytest.raises(secrets.MasterKeyError):
        secrets.put_json("x", {"a": 1})


def test_a_good_key_file_stores_everything_encrypted_and_never_in_the_keyring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = tmp_path / "master.key"
    key.write_text(Fernet.generate_key().decode() + "\n")  # trailing newline from copy & paste
    monkeypatch.setenv("JKU_HUB_MASTER_KEY_FILE", str(key))
    secrets.check_master_key()
    secrets.put_json("probe", {"a": 1})
    secrets.set_credential(engine_mod.USERNAME_KEY, "k01234567")
    assert secrets.get_json("probe") == {"a": 1}
    assert secrets.get_credential(engine_mod.USERNAME_KEY) == "k01234567"
    assert keyring.get_password(secrets.SERVICE, engine_mod.USERNAME_KEY) is None
    stored = b"".join(p.read_bytes() for p in (tmp_path / "data").rglob("*.fernet"))
    assert b"k01234567" not in stored and b'"a"' not in stored


def test_no_key_file_means_the_keyring_as_before() -> None:
    secrets.check_master_key()  # nothing to check
    secrets.put_json("probe", {"a": 1})
    assert keyring.get_password(secrets.SERVICE, "fernet-master-key") is not None


def test_new_master_key_prints_a_key_and_works_even_with_a_broken_key_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JKU_HUB_MASTER_KEY_FILE", str(tmp_path / "missing.key"))
    monkeypatch.setattr(sys, "argv", ["jku-hub", "new-master-key"])
    cli.main()
    printed = capsys.readouterr().out.strip()
    Fernet(printed.encode())  # a valid key
    assert not (tmp_path / "missing.key").exists()  # printed only, never saved


# -- the host check ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "status"),
    [("hub.example.com", 200), ("127.0.0.1", 200), ("localhost", 200), ("evil.example", 400)],
)
def test_only_the_own_domain_and_loopback_are_answered(
    tmp_path: Path, host: str, status: int
) -> None:
    r = runner(tmp_path)
    settings = Settings(scheduler=False, allowed_hosts=["hub.example.com"])
    client = TestClient(create_app(Runtime(r.engine, r, settings)))
    assert client.get("/api/health", headers={"host": host}).status_code == status

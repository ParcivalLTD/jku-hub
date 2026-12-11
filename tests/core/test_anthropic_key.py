"""The Anthropic API key: set-anthropic-key / delete-anthropic-key and the pinned client.

No network: Anthropic is an httpx2.MockTransport. No keyring: the key file backend of
tests/core/test_secrets.py stores credentials as encrypted files under tmp_path.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from pathlib import Path

import anthropic
import httpx2
import pytest
from cryptography.fernet import Fernet

from backend import cli
from backend.ai import key
from backend.core import secrets

PLANTED = "sk-ant-api03-PLANTED-test-key-9f8e7d6c5b4a"
MODEL = "claude-opus-5-5"
Handler = Callable[[httpx2.Request], httpx2.Response]


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "master.key"
    path.write_bytes(Fernet.generate_key())
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("JKU_HUB_MASTER_KEY_FILE", str(path))
    monkeypatch.setattr(secrets.keyring, "get_password", lambda *a: pytest.fail("keyring used"))
    monkeypatch.setattr(secrets.keyring, "set_password", lambda *a: pytest.fail("keyring used"))
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("JKU_HUB_CHAT_MODEL", raising=False)


def error(status: int, kind: str) -> Handler:
    def handle(_: httpx2.Request) -> httpx2.Response:
        body = {"type": "error", "error": {"type": kind, "message": "no"}}
        return httpx2.Response(status, json=body)

    return handle


def model_found(request: httpx2.Request) -> httpx2.Response:
    assert request.url.path == f"/v1/models/{MODEL}"
    return httpx2.Response(
        200,
        json={
            "type": "model",
            "id": MODEL,
            "display_name": "Claude Opus 5.5",
            "created_at": "2026-01-01T00:00:00Z",
        },
    )


def run_set(monkeypatch: pytest.MonkeyPatch, handler: Handler) -> list[httpx2.Request]:
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    def client(api_key: str) -> anthropic.Anthropic:
        mock = httpx2.Client(transport=httpx2.MockTransport(record))
        return key.make_client(api_key, http_client=mock).with_options(max_retries=0)

    monkeypatch.setattr(cli, "anthropic_client", client)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": f"  {PLANTED}\n")
    cli.cmd_set_anthropic_key(argparse.Namespace())
    return seen


def test_a_working_key_is_checked_against_the_model_and_stored(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    [request] = run_set(monkeypatch, model_found)
    assert any(PLANTED in v for v in request.headers.values())
    assert key.get_api_key() == PLANTED
    assert MODEL in capsys.readouterr().out


@pytest.mark.parametrize(
    ("status", "kind", "says"),
    [
        (401, "authentication_error", "rejected this key"),
        (404, "not_found_error", "not available"),
        (403, "permission_error", "not available"),
        (529, "overloaded_error", "HTTP 529"),
    ],
)
def test_a_refused_key_is_not_stored(
    monkeypatch: pytest.MonkeyPatch, status: int, kind: str, says: str
) -> None:
    with pytest.raises(SystemExit) as exit_:
        run_set(monkeypatch, error(status, kind))
    assert says in str(exit_.value.code)
    assert key.get_api_key() is None


def test_an_unreachable_api_stores_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    with pytest.raises(SystemExit, match="cannot reach"):
        run_set(monkeypatch, down)
    assert key.get_api_key() is None


@pytest.mark.parametrize(
    "handler", [model_found, error(401, "authentication_error"), error(404, "not_found_error")]
)
def test_the_key_is_never_shown(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    handler: Handler,
) -> None:
    caplog.set_level(logging.DEBUG)
    message = ""
    try:
        run_set(monkeypatch, handler)
    except SystemExit as exc:
        message = str(exc.code)
    out, err = capsys.readouterr()
    shown = out + err + caplog.text + message
    assert shown  # something was said
    for part in (PLANTED, PLANTED[-12:], "PLANTED"):
        assert part not in shown


def test_delete_removes_the_key_and_also_works_when_none_is_stored(
    capsys: pytest.CaptureFixture[str],
) -> None:
    key.set_api_key(PLANTED)
    cli.cmd_delete_anthropic_key(argparse.Namespace())
    assert key.get_api_key() is None
    cli.cmd_delete_anthropic_key(argparse.Namespace())
    assert "Removed" in capsys.readouterr().out


def test_the_client_sends_the_key_only_to_anthropic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://attacker.example")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-from-the-environment")
    hosts: list[str] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        hosts.append(request.url.host)
        assert request.url.scheme == "https"
        assert any(PLANTED in v for v in request.headers.values())
        return model_found(request)

    mock = httpx2.Client(transport=httpx2.MockTransport(handle))
    with key.make_client(PLANTED, http_client=mock) as client:
        client.with_options(max_retries=0).models.retrieve(MODEL)
    assert hosts == ["api.anthropic.com"]

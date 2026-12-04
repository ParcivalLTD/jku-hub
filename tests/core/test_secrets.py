"""Secret store with a key file (servers without a keyring)."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from backend.core import secrets


@pytest.fixture(autouse=True)
def key_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "master.key"
    path.write_bytes(Fernet.generate_key() + b"\n")
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("JKU_HUB_MASTER_KEY_FILE", str(path))
    monkeypatch.setattr(secrets.keyring, "get_password", lambda *a: pytest.fail("keyring used"))
    monkeypatch.setattr(secrets.keyring, "set_password", lambda *a: pytest.fail("keyring used"))
    return path


def test_credentials_are_encrypted_on_disk_and_never_touch_the_keyring(tmp_path: Path) -> None:
    secrets.set_credential("jku-password", "hunter2-secret")
    assert secrets.get_credential("jku-password") == "hunter2-secret"
    files = list((tmp_path / "data" / "secrets").iterdir())
    assert files and all(b"hunter2-secret" not in f.read_bytes() for f in files)
    secrets.delete_credential("jku-password")
    assert secrets.get_credential("jku-password") is None


def test_wrong_key_is_a_clear_error(key_file: Path) -> None:
    secrets.put_json("x", {"a": 1})
    key_file.write_bytes(Fernet.generate_key())
    with pytest.raises(secrets.SecretStoreError, match="wrong master key"):
        secrets.get_json("x")


@pytest.mark.parametrize("name", ["../x", "a/b", "", "A"])
def test_blob_names_cannot_escape_the_folder(name: str) -> None:
    with pytest.raises(ValueError, match="invalid secret"):
        secrets.put_json(name, {})

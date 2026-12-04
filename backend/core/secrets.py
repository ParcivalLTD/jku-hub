"""Credential and secret storage.

* Small secrets (JKU username and password, optional TOTP secret, the Fernet master key) live in
  the OS keyring: Windows Credential Manager, macOS Keychain or Secret Service on Linux.
* Larger secrets (browser storage state, session cookies, tokenized feed URLs, Moodle web-service
  tokens, the list of PII terms used for scrubbing) are Fernet-encrypted files under
  ``data_dir()/secrets``. The Fernet key lives in the keyring.
* Headless servers without a keyring backend can provide the master key through a file
  (``JKU_HUB_MASTER_KEY_FILE``, e.g. a docker secret). Never through an environment variable,
  because those leak into ``docker inspect`` and process listings.

Nothing in this module logs or prints secret values.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
from pathlib import Path
from typing import Any

import keyring
import keyring.errors
from cryptography.fernet import Fernet, InvalidToken

from backend.core.paths import secrets_dir

SERVICE = "jku-hub"
_MASTER_KEY_NAME = "fernet-master-key"
_BLOB_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")


class SecretStoreError(RuntimeError):
    """Raised when a secret exists but cannot be read (wrong key, corrupted file)."""


class MasterKeyError(SecretStoreError):
    """The server's key file is missing, unreadable or not a key."""


def _master_key() -> bytes:
    key_file = os.environ.get("JKU_HUB_MASTER_KEY_FILE")
    if key_file:
        return _key_from_file(Path(key_file))
    key = keyring.get_password(SERVICE, _MASTER_KEY_NAME)
    if key is None:
        key = Fernet.generate_key().decode()
        keyring.set_password(SERVICE, _MASTER_KEY_NAME, key)
    return key.encode()


def _key_from_file(path: Path) -> bytes:
    try:
        key = path.read_bytes().strip()
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise MasterKeyError(
            f"cannot read the key file {path} ({reason}). Create a key with "
            "'jku-hub new-master-key' and provide it as that file (on Coolify: a File Mount); "
            "see docs/deploy.md"
        ) from None
    try:
        Fernet(key)
    except ValueError:
        raise MasterKeyError(
            f"the key file {path} does not hold a key from 'jku-hub new-master-key'"
        ) from None
    return key


def check_master_key() -> None:
    """Fail at start, with a clear message, when the server's key file is not usable."""
    if os.environ.get("JKU_HUB_MASTER_KEY_FILE"):
        _master_key()


def _fernet() -> Fernet:
    return Fernet(_master_key())


def _blob_path(name: str) -> Path:
    if not _BLOB_NAME_RE.fullmatch(name):
        raise ValueError(f"invalid secret blob name: {name!r}")
    return secrets_dir() / f"{name}.fernet"


# --- keyring-backed credentials -------------------------------------------------------------


def _without_keyring() -> bool:
    """Servers without a keyring: credentials become encrypted files like every other secret."""
    return bool(os.environ.get("JKU_HUB_MASTER_KEY_FILE"))


def set_credential(name: str, value: str) -> None:
    if _without_keyring():
        put_blob(f"credential-{name}", value.encode())
    else:
        keyring.set_password(SERVICE, name, value)


def get_credential(name: str) -> str | None:
    if _without_keyring():
        raw = get_blob(f"credential-{name}")
        return raw.decode() if raw is not None else None
    return keyring.get_password(SERVICE, name)


def delete_credential(name: str) -> None:
    if _without_keyring():
        delete_blob(f"credential-{name}")
        return
    with contextlib.suppress(keyring.errors.PasswordDeleteError):
        keyring.delete_password(SERVICE, name)


# --- encrypted blobs ------------------------------------------------------------------------


def put_blob(name: str, data: bytes) -> None:
    path = _blob_path(name)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(_fernet().encrypt(data))
    os.replace(tmp, path)


def get_blob(name: str) -> bytes | None:
    path = _blob_path(name)
    if not path.exists():
        return None
    try:
        return _fernet().decrypt(path.read_bytes())
    except InvalidToken as exc:
        raise SecretStoreError(
            f"cannot decrypt secret {name!r}: wrong master key or corrupted file"
        ) from exc


def delete_blob(name: str) -> None:
    _blob_path(name).unlink(missing_ok=True)


def put_json(name: str, obj: Any) -> None:
    put_blob(name, json.dumps(obj).encode())


def get_json(name: str) -> Any | None:
    raw = get_blob(name)
    return None if raw is None else json.loads(raw)


# --- PII terms used for scrubbing recon output and test fixtures ----------------------------

_PII_BLOB = "pii-terms"


def get_pii_terms() -> set[str]:
    terms = get_json(_PII_BLOB)
    return set(terms) if terms else set()


def add_pii_terms(terms: set[str]) -> None:
    current = get_pii_terms()
    merged = current | {t for t in terms if len(t) >= 4}
    if merged != current:
        put_json(_PII_BLOB, sorted(merged))

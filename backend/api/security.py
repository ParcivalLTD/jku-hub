"""Local UI password and sessions.

The password is stored as a scrypt hash in the encrypted secret store. Session tokens are random,
stored only as SHA-256 hashes, and sent as an HttpOnly, SameSite=Strict cookie.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine
from sqlmodel import Session, col, delete

from backend.core.models import UiSession, to_db
from backend.core.secrets import get_json, put_json

COOKIE = "jkuhub_session"
SESSION_DAYS = 30
MIN_PASSWORD_LENGTH = 10
_BLOB = "ui-password"
_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)


def set_ui_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"the UI password needs at least {MIN_PASSWORD_LENGTH} characters")
    salt = os.urandom(16)
    put_json(_BLOB, {"salt": salt.hex(), "hash": _derive(password, salt).hex()})


def password_is_set() -> bool:
    return get_json(_BLOB) is not None


def verify_ui_password(password: str) -> bool:
    stored = get_json(_BLOB)
    if not stored:
        return False
    candidate = _derive(password, bytes.fromhex(stored["salt"]))
    return hmac.compare_digest(candidate, bytes.fromhex(stored["hash"]))


class LoginThrottle:
    """At most ``limit`` failed UI logins per ``window_s``, for everyone together."""

    def __init__(self, limit: int = 5, window_s: float = 300.0) -> None:
        self.limit = limit
        self.window_s = window_s
        self._failures: deque[float] = deque()
        self._lock = threading.Lock()

    def blocked(self) -> bool:
        with self._lock:
            while self._failures and self._failures[0] < time.monotonic() - self.window_s:
                self._failures.popleft()
            return len(self._failures) >= self.limit

    def failure(self) -> None:
        with self._lock:
            self._failures.append(time.monotonic())


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(engine: Engine) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    with Session(engine) as s:
        s.exec(delete(UiSession).where(col(UiSession.expires_at) < to_db(now)))
        expires = to_db(now + timedelta(days=SESSION_DAYS))
        s.add(UiSession(token_hash=_token_hash(token), expires_at=expires))
        s.commit()
    return token


def session_valid(engine: Engine, token: str | None) -> bool:
    if not token or not password_is_set():
        return False
    with Session(engine) as s:
        row = s.get(UiSession, _token_hash(token))
        return row is not None and row.expires_at > to_db(datetime.now(UTC))


def end_session(engine: Engine, token: str | None) -> None:
    if not token:
        return
    with Session(engine) as s:
        row = s.get(UiSession, _token_hash(token))
        if row is not None:
            s.delete(row)
            s.commit()


def end_all_sessions(engine: Engine) -> None:
    with Session(engine) as s:
        s.exec(delete(UiSession))
        s.commit()

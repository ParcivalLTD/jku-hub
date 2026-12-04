"""Encrypted JKU session: browser storage state in, scoped ``httpx`` cookies out."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from backend.core.policy import IDP_HOSTS
from backend.core.secrets import delete_blob, get_json, put_json

_SESSION_BLOB = "session-state"
_AUTH_BLOB = "auth-state"


class SessionStore:
    """Cookies of the logged-in browser. IdP cookies never leave the browser profile."""

    def save(self, storage_state: dict[str, Any]) -> None:
        cookies = [
            c
            for c in storage_state.get("cookies", [])
            if str(c.get("domain", "")).lstrip(".") not in IDP_HOSTS
        ]
        put_json(_SESSION_BLOB, {"cookies": cookies, "saved_at": datetime.now(UTC).isoformat()})

    def exists(self) -> bool:
        state = get_json(_SESSION_BLOB)
        return bool(state and state.get("cookies"))

    def cookies(self) -> httpx.Cookies:
        jar = httpx.Cookies()
        state = get_json(_SESSION_BLOB) or {}
        for c in state.get("cookies", []):
            jar.set(c["name"], c["value"], domain=c["domain"], path=c.get("path", "/"))
        return jar

    def update(self, jar: httpx.Cookies) -> None:
        """Persist cookies the servers rotated during a sync."""
        state = get_json(_SESSION_BLOB)
        if not state:
            return
        known = {
            (c["name"], c["domain"].lstrip("."), c.get("path", "/")): c for c in state["cookies"]
        }
        changed = False
        for cookie in jar.jar:
            key = (cookie.name, cookie.domain.lstrip("."), cookie.path)
            if key in known and cookie.value and known[key]["value"] != cookie.value:
                known[key]["value"] = cookie.value
                changed = True
        if changed:
            put_json(_SESSION_BLOB, state)

    def clear(self) -> None:
        delete_blob(_SESSION_BLOB)


class AutoLoginGuard:
    """Account-lockout protection for unattended logins.

    ``begin()`` blocks further automatic logins *before* the password is submitted; only
    ``succeeded()`` lifts the block. A wrong password, an unexpected page or a crash therefore
    leaves automatic login blocked until the owner logs in by hand or stores new credentials.
    """

    def blocked_reason(self) -> str | None:
        state = get_json(_AUTH_BLOB) or {}
        return state.get("reason") if state.get("blocked") else None

    def begin(self) -> None:
        self._write(True, "the last automatic login did not finish")

    def failed(self, reason: str) -> None:
        self._write(True, reason)

    def succeeded(self) -> None:
        self._write(False, None)

    reset = succeeded

    @staticmethod
    def _write(blocked: bool, reason: str | None) -> None:
        put_json(
            _AUTH_BLOB,
            {"blocked": blocked, "reason": reason, "at": datetime.now(UTC).isoformat()},
        )

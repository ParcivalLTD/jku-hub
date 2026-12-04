"""Glue between the app and the notification service: one run at a time, and the test message."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
from sqlalchemy import Engine
from sqlmodel import Session

from backend.core.config import Settings
from backend.core.secrets import get_credential
from backend.notify import ntfy
from backend.notify.rules import Message
from backend.notify.service import Summary, run_notifications

log = logging.getLogger(__name__)
TOKEN_KEY = "ntfy-token"  # noqa: S105 (the keyring entry's name, not a secret)
TEST_MESSAGE = Message(
    key="test",
    title="JKU Hub",
    body="Test message: notifications from JKU Hub reach this device.",
    priority="default",
    tags=("white_check_mark",),
)


class NotConfigured(Exception):
    pass


class Notifier:
    """Runs after syncs and on its own schedule; the lock keeps two runs from sending twice."""

    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        token: Callable[[], str | None] = lambda: get_credential(TOKEN_KEY),
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.engine = engine
        self.settings = settings
        self.transport = transport
        self.token = token
        self.now = now
        self._lock = threading.Lock()

    def _client(self) -> httpx.Client:
        # trust_env=False: no proxy from the environment sees the token
        return httpx.Client(transport=self.transport, trust_env=False, follow_redirects=False)

    def run(self) -> Summary | None:
        """Never raises: notifications must not break a sync."""
        url = self.settings.ntfy_url
        if not url:
            return None
        try:
            with self._lock, self._client() as client, Session(self.engine) as s:
                sender = ntfy.make_sender(
                    url, self.token(), client, allow_public=self.settings.ntfy_allow_public
                )
                summary = run_notifications(s, self.now(), self.settings, sender)
        except Exception:
            log.exception("notification run failed")
            return None
        if summary.sent or summary.failed or summary.baseline:
            log.info(
                "notifications: %d sent, %d failed, %d deferred%s",
                summary.sent,
                summary.failed,
                summary.deferred,
                " (first run: recorded without sending)" if summary.baseline else "",
            )
        return summary

    def test(self) -> None:
        """Send the test message now. Raises NotConfigured or ntfy.NotifyError (safe text)."""
        url = self.settings.ntfy_url
        if not url:
            raise NotConfigured("notifications are not configured (JKU_HUB_NTFY_URL)")
        with self._client() as client:
            ntfy.send(
                TEST_MESSAGE,
                url,
                self.token(),
                client,
                allow_public=self.settings.ntfy_allow_public,
            )

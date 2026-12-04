"""JKU login through a real browser (the only login path, see docs/endpoints.md section 1).

* Unattended: fills the NetIQ form on ``access.jku.at`` with credentials from the OS keyring,
  **once**. Any failure blocks further automatic logins (``AutoLoginGuard``).
* Headed: opens a visible window and waits for the owner to log in by hand.

A second factor, CAPTCHA or risk prompt is never automated and the browser never disguises
itself: an unexpected page ends the attempt and the UI asks for a manual login.

The password is typed only into ``https://access.jku.at``. The browser profile is persistent and
private to JKU Hub; the owner's own browser profile is never used.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from backend.auth.session import AutoLoginGuard, SessionStore
from backend.core.paths import data_dir
from backend.core.secrets import get_credential

USERNAME_KEY = "jku-username"
PASSWORD_KEY = "jku-password"  # noqa: S105 (keyring entry name, not a secret)

NETIQ_HOST = "access.jku.at"
MOODLE_LOGIN = "https://moodle.jku.at/login/index.php"
LOGGED_IN_MARKER = "/login/logout.php?sesskey="
# Protected, side-effect-free pages that make each service create its own session cookie.
SILENT_SSO = {
    "kusss": ("www.kusss.jku.at", "https://www.kusss.jku.at/kusss/login.action?log=1"),
    "myjku": ("my.jku.at", "https://my.jku.at/api2/calendar/cockpit/termInfo"),
}


class LoginFailed(Exception):
    """Login did not succeed. The message is safe to show in the UI."""


class PageLike(Protocol):
    """The part of a Playwright page the login loop needs (faked in tests)."""

    @property
    def url(self) -> str: ...
    def content(self) -> str: ...
    def wait_for_timeout(self, timeout: float) -> None: ...


def _host(url: str) -> str:
    parts = urlsplit(url)
    return (parts.hostname or "").lower() if parts.scheme == "https" else ""


def is_moodle_logged_in(url: str, html: str) -> bool:
    return _host(url) == "moodle.jku.at" and LOGGED_IN_MARKER in html


def shows_password_form(url: str, html: str) -> bool:
    return _host(url) == NETIQ_HOST and "Ecom_Password" in html and "Ecom_User_ID" in html


def wait_for_login(
    page: PageLike,
    *,
    submit: Callable[[], None] | None,
    timeout_s: float,
    settle_s: float = 8.0,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Drive one login attempt. ``submit`` types the credentials; None means a human logs in.

    ``submit`` is called at most once. If the form is still there ``settle_s`` after submitting,
    the credentials were rejected.
    """
    deadline = clock() + timeout_s
    submitted_at: float | None = None
    while clock() < deadline:
        try:
            url, html = page.url, page.content()
        except PlaywrightError as exc:
            if "closed" in str(exc).lower():
                raise LoginFailed("the login window was closed before the login finished") from exc
            page.wait_for_timeout(500)  # navigating
            continue
        if is_moodle_logged_in(url, html):
            return
        if submit is not None and shows_password_form(url, html):
            if submitted_at is None:
                submit()
                submitted_at = clock()
            elif clock() - submitted_at > settle_s:
                raise LoginFailed("JKU rejected the stored username or password")
        page.wait_for_timeout(500)
    if submit is None:
        raise LoginFailed("the manual login was not finished in time")
    raise LoginFailed("JKU showed an unexpected page during login; please log in by hand once")


class AuthEngine:
    def __init__(
        self, store: SessionStore, guard: AutoLoginGuard, profile_dir: Path | None = None
    ) -> None:
        self.store = store
        self.guard = guard
        self._profile_dir = profile_dir
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        return self._lock.locked()

    def can_login_automatically(self, *, owner_requested: bool = False) -> tuple[bool, str]:
        reason = self.guard.blocked_reason()
        if reason and not owner_requested:
            return False, f"automatic login is paused: {reason}"
        if not (get_credential(USERNAME_KEY) and get_credential(PASSWORD_KEY)):
            return False, "no JKU credentials stored (run: jku-hub set-credentials)"
        return True, ""

    def login(
        self, *, headed: bool, timeout_s: float | None = None, owner_requested: bool = False
    ) -> list[str]:
        """Log in and store the session. Returns the services that have a session.

        ``owner_requested``: the owner asked for this background login (a server has no window
        for a login by hand), so a block left by an earlier failed automatic login does not stop
        it. It is still one attempt, and a failure blocks automatic logins again.
        """
        if not headed:
            ok, reason = self.can_login_automatically(owner_requested=owner_requested)
            if not ok:
                raise LoginFailed(reason)
        if not self._lock.acquire(blocking=False):
            raise LoginFailed("a login is already in progress")
        try:
            try:
                services = self._run(headed, timeout_s or (300.0 if headed else 90.0))
            except PlaywrightError as exc:
                # Playwright messages can contain URLs with session data: never pass them on.
                raise LoginFailed(f"the login browser failed ({type(exc).__name__})") from exc
            self.guard.succeeded()
            return services
        except LoginFailed as exc:
            if not headed and self.guard.blocked_reason():
                self.guard.failed(str(exc))  # credentials were submitted: keep the block, say why
            raise
        finally:
            self._lock.release()

    # -- browser ----------------------------------------------------------------------------

    def _run(self, headed: bool, timeout_s: float) -> list[str]:
        with sync_playwright() as p:
            context = self._launch(p, headed)
            try:
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(MOODLE_LOGIN, wait_until="domcontentloaded")
                submit = None if headed else (lambda: self._submit(page))
                wait_for_login(page, submit=submit, timeout_s=timeout_s)
                services = ["moodle"]
                for name, (host, url) in SILENT_SSO.items():
                    if self._silent_sso(page, host, url):
                        services.append(name)
                self.store.save(dict(context.storage_state()))
                return services
            finally:
                context.close()

    def _submit(self, page: Page) -> None:
        if _host(page.url) != NETIQ_HOST:
            raise LoginFailed("refusing to type the password outside access.jku.at")
        username, password = get_credential(USERNAME_KEY), get_credential(PASSWORD_KEY)
        if not username or not password:
            raise LoginFailed("no JKU credentials stored")
        self.guard.begin()
        page.locator("input[name=Ecom_User_ID]").fill(username)
        field = page.locator("input[name=Ecom_Password]")
        field.fill(password)
        field.press("Enter")

    @staticmethod
    def _silent_sso(page: Page, host: str, url: str) -> bool:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            for _ in range(40):
                if _host(page.url) == host:
                    return True
                page.wait_for_timeout(500)
        except PlaywrightError:
            return False
        return False

    def _launch(self, p: Playwright, headed: bool) -> BrowserContext:
        profile = self._profile_dir or data_dir() / "browser-profile"
        profile.mkdir(parents=True, exist_ok=True)
        # One browser for headed and headless runs, so the profile is never shared across builds.
        errors: list[str] = []
        for channel in ("chrome", "msedge", None):
            try:
                return p.chromium.launch_persistent_context(
                    str(profile),
                    channel=channel,
                    headless=not headed,
                    no_viewport=headed,
                    timezone_id="Europe/Vienna",
                )
            except PlaywrightError as exc:
                errors.append(f"{channel or 'bundled'}: {str(exc).splitlines()[0][:80]}")
        raise LoginFailed("no usable browser found (" + "; ".join(errors) + ")")

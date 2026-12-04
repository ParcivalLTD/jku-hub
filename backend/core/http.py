"""The only way JKU Hub talks to JKU over plain HTTP.

``PoliteClient`` wraps ``httpx.Client`` and adds, for every request and every redirect hop:

* the read-only allow-list (``backend.core.policy``);
* a per-host minimum gap (default 2 s) plus jitter;
* retries with exponential backoff on timeouts, 5xx and 429 (``Retry-After`` honoured);
* session-expiry detection: any redirect to the IdP raises ``AuthRequired`` instead of following;
* optional storage of raw text responses for debugging (``RawStore``).

It is synchronous on purpose: syncs run in scheduler threads and are sequential per host.
"""

from __future__ import annotations

import hashlib
import logging
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from backend.connectors.base import AuthRequired, Unavailable
from backend.core import policy
from backend.core.rawstore import RawStore

# httpx/httpcore log full URLs at INFO/DEBUG; ours can contain feed tokens and session keys.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)

USER_AGENT = "jku-hub/0.1 (personal, read-only; +local)"
MAX_REDIRECTS = 5


class TooLarge(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Downloaded:
    url: str  # the final URL, after redirects
    status: int
    content_type: str
    size: int
    sha256: str


class PoliteClient:
    def __init__(
        self,
        cookies: httpx.Cookies | None = None,
        *,
        min_interval_s: float = 2.0,
        jitter_s: float = 0.5,
        max_retries: int = 3,
        timeout_s: float = 30.0,
        raw_store: RawStore | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Any = time.sleep,
        activity_views: bool = False,
    ) -> None:
        self._client = httpx.Client(
            cookies=cookies,
            # myJKU and Moodle answer in the requested language; titles and grade texts must be
            # stable and match the German curriculum.
            headers={"User-Agent": USER_AGENT, "Accept-Language": "de-AT,de;q=0.9"},
            timeout=timeout_s,
            follow_redirects=False,
            transport=transport,
        )
        self.min_interval_s = min_interval_s
        self.jitter_s = jitter_s
        self.max_retries = max_retries
        self.raw_store = raw_store
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self.request_count = 0
        # only the client of a download the owner confirmed may open file and folder pages
        self.activity_views = activity_views

    # -- public API -------------------------------------------------------------------------

    @property
    def cookies(self) -> httpx.Cookies:
        return self._client.cookies

    def get(
        self, url: str, *, connector: str, endpoint: str, params: dict[str, Any] | None = None
    ) -> httpx.Response:
        return self.request("GET", url, connector=connector, endpoint=endpoint, params=params)

    def post(
        self,
        url: str,
        *,
        connector: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        json: Any = None,
        follow_redirects: bool = True,
    ) -> httpx.Response:
        return self.request(
            "POST",
            url,
            connector=connector,
            endpoint=endpoint,
            data=data,
            json=json,
            follow_redirects=follow_redirects,
        )

    def request(
        self,
        method: str,
        url: str,
        *,
        connector: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        json: Any = None,
        follow_redirects: bool = True,
    ) -> httpx.Response:
        if params:
            url = str(httpx.URL(url, params=params))
        response = self._send_checked(method, url, data=data, json=json)
        hops = 0
        while follow_redirects and response.is_redirect:
            location = urljoin(str(response.url), response.headers.get("location", ""))
            if (urlsplit(location).hostname or "") in policy.IDP_HOSTS:
                raise AuthRequired(f"{connector}: session expired (redirected to the JKU login)")
            hops += 1
            if hops > MAX_REDIRECTS:
                raise Unavailable(f"{connector}: too many redirects at {endpoint}")
            # 303 and 302-after-POST become GET, as browsers do
            response = self._send_checked("GET", location)
        if response.is_redirect and not follow_redirects:
            location = response.headers.get("location", "")
            if (urlsplit(urljoin(str(response.url), location)).hostname or "") in policy.IDP_HOSTS:
                raise AuthRequired(f"{connector}: session expired (redirected to the JKU login)")
        if self.raw_store is not None and response.status_code < 300:
            ctype = response.headers.get("content-type", "")
            if any(t in ctype for t in ("json", "html", "calendar", "text/plain")):
                self.raw_store.save(connector, endpoint, response.text, ctype)
        return response

    def download(
        self, url: str, target: Path, *, connector: str, endpoint: str, max_bytes: int
    ) -> Downloaded:
        """GET ``url``, following redirects (each hop checked), and stream a 200 body to ``target``.

        Nothing is kept in memory or in the raw store. A non-200 answer is returned without a
        body (``target`` is not created). ``TooLarge`` is raised (and ``target`` removed) when the
        body exceeds ``max_bytes``.
        """
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            policy.check("GET", current, None, activity_views=self.activity_views)
            host = urlsplit(current).hostname or ""
            attempt = 0
            while True:
                self._throttle(host)
                try:
                    with self._client.stream("GET", current) as response:
                        self.request_count += 1
                        status = response.status_code
                        if status == 429 or status >= 500:
                            if attempt >= self.max_retries:
                                raise Unavailable(f"{host} answered HTTP {status} ({endpoint})")
                            retry_after = response.headers.get("retry-after")
                        elif response.is_redirect:
                            location = urljoin(current, response.headers.get("location", ""))
                            break
                        elif status != 200:
                            return Downloaded(current, status, "", 0, "")
                        else:
                            return self._write(response, current, target, max_bytes)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if attempt >= self.max_retries:
                        raise Unavailable(f"{host} unreachable ({type(exc).__name__})") from exc
                    retry_after = None
                self._backoff(attempt, retry_after)
                attempt += 1
            if (urlsplit(location).hostname or "") in policy.IDP_HOSTS:
                raise AuthRequired(f"{connector}: session expired (redirected to the JKU login)")
            current = location
        raise Unavailable(f"{connector}: too many redirects at {endpoint}")

    @staticmethod
    def _write(response: httpx.Response, url: str, target: Path, max_bytes: int) -> Downloaded:
        digest, size = hashlib.sha256(), 0
        # exclusive create first: an existing file is never touched, and the cleanup below
        # only ever removes the file this download created
        out = target.open("xb")
        try:
            with out:
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise TooLarge(f"larger than {max_bytes // (1024 * 1024)} MB")
                    digest.update(chunk)
                    out.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return Downloaded(
            url, 200, response.headers.get("content-type", ""), size, digest.hexdigest()
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- internals --------------------------------------------------------------------------

    def _send_checked(
        self, method: str, url: str, *, data: Any = None, json: Any = None
    ) -> httpx.Response:
        policy.check(
            method, url, policy.body_for_check(data, json), activity_views=self.activity_views
        )
        host = urlsplit(url).hostname or ""
        attempt = 0
        while True:
            self._throttle(host)
            try:
                response = self._client.request(method, url, data=data, json=json)
                self.request_count += 1
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self.max_retries:
                    raise Unavailable(f"{host} unreachable ({type(exc).__name__})") from exc
                self._backoff(attempt, None)
                attempt += 1
                continue
            if response.status_code == 429 or response.status_code >= 500:
                if attempt >= self.max_retries:
                    raise Unavailable(
                        f"{host} answered HTTP {response.status_code} ({method} {urlsplit(url).path})"
                    )
                self._backoff(attempt, response.headers.get("retry-after"))
                attempt += 1
                continue
            return response

    def _throttle(self, host: str) -> None:
        with self._lock:
            now = time.monotonic()
            wait = (
                self._last.get(host, -1e9)
                + self.min_interval_s
                + random.uniform(0, self.jitter_s)
                - now
            )
            if wait > 0:
                self._sleep(wait)
            self._last[host] = time.monotonic()

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        delay = min(60.0, 2.0 * (2**attempt)) + random.uniform(0, 1)
        if retry_after and retry_after.isdigit():
            delay = min(120.0, max(delay, float(retry_after)))
        self._sleep(delay)

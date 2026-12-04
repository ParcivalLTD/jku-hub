"""Incremental, redact-on-write network recorder for recon captures.

Replaces Playwright's built-in HAR recorder, which only writes on ``context.close()``. On
2026-11-27 that close hung until the open tabs were closed by hand (cause not established: an
endless event stream alone does not reproduce it). This recorder:

* writes each finished or failed request as one JSON line, as soon as it completes, so nothing
  is lost if the browser hangs or is killed;
* redacts secrets *before* writing (password fields, cookies, tokens, SAML, JWTs, and the
  username learned from the login POST), so a raw password never reaches the disk;
* records streaming responses (``text/event-stream``) as headers-only entries when they start;
* drops bodies of binary/script/style responses and caps text bodies at 2 MB.

``to_har()`` turns the JSONL into a HAR (re-scrubbing with every PII term learned during the
session) so the existing summarizer can read it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Request, Response
from playwright.sync_api import Error as PlaywrightError

from tools.recon.har_redact import redact_har

MAX_TEXT_BYTES = 2_000_000
_TEXT_MIME = re.compile(r"html|json|xml|text/plain|calendar|x-www-form-urlencoded", re.I)
_CHARSET = re.compile(r"charset=([\w-]+)", re.I)


def _iso(epoch_ms: float | None) -> str:
    if not epoch_ms or epoch_ms < 0:
        return datetime.now(UTC).isoformat()
    return datetime.fromtimestamp(epoch_ms / 1000, UTC).isoformat()


def _headers(pairs: Sequence[Mapping[str, object]]) -> list[dict[str, str]]:
    return [{"name": str(h["name"]), "value": str(h["value"])} for h in pairs]


class NetLog:
    def __init__(self, path: Path, pii_terms: set[str]) -> None:
        self.path = path
        self.terms = set(pii_terms)
        self.count = 0
        self._fh = path.open("a", encoding="utf-8")

    # -- wiring ---------------------------------------------------------------------------

    def attach(self, context: BrowserContext) -> None:
        context.on("requestfinished", self._on_finished)
        context.on("requestfailed", self._on_failed)
        context.on("response", self._on_response)

    def detach(self, context: BrowserContext) -> None:
        context.remove_listener("requestfinished", self._on_finished)
        context.remove_listener("requestfailed", self._on_failed)
        context.remove_listener("response", self._on_response)

    def close(self) -> None:
        self._fh.close()

    # -- event handlers (never raise: a recorder bug must not kill the capture) -----------

    def _on_finished(self, request: Request) -> None:
        try:
            response = request.response()
            self._write(self._entry(request, response, failure=None))
        except Exception as exc:
            self._write_error(request, exc)

    def _on_failed(self, request: Request) -> None:
        try:
            self._write(self._entry(request, None, failure=request.failure or "failed"))
        except Exception as exc:
            self._write_error(request, exc)

    def _on_response(self, response: Response) -> None:
        # Streams never reach "requestfinished"; log their start so the endpoint is documented.
        try:
            if "event-stream" in (response.headers.get("content-type") or ""):
                entry = self._entry(response.request, response, failure=None, with_body=False)
                entry["_jkuhubStreaming"] = True
                self._write(entry)
        except Exception as exc:
            self._write_error(response.request, exc)

    # -- entry building -------------------------------------------------------------------

    def _entry(
        self,
        request: Request,
        response: Response | None,
        failure: str | None,
        with_body: bool = True,
    ) -> dict[str, Any]:
        timing = request.timing
        req: dict[str, Any] = {
            "method": request.method,
            "url": request.url,
            "headers": _headers(request.headers_array()),
            "cookies": [],
            "queryString": [],
        }
        post = request.post_data
        if post is not None:
            mime = request.headers.get("content-type", "")
            req["postData"] = {"mimeType": mime, "text": post}
        res: dict[str, Any] = {"status": 0, "headers": [], "cookies": [], "content": {}}
        if response is not None:
            mime = response.headers.get("content-type", "")
            res = {
                "status": response.status,
                "statusText": response.status_text,
                "headers": _headers(response.headers_array()),
                "cookies": [],
                "content": {"mimeType": mime},
            }
            if with_body and _TEXT_MIME.search(mime) and not 300 <= response.status < 400:
                res["content"].update(self._body(response, mime))
        entry: dict[str, Any] = {
            "startedDateTime": _iso(timing.get("startTime")),
            "_resourceType": request.resource_type,
            "request": req,
            "response": res,
        }
        if failure:
            entry["_failure"] = failure
        return entry

    @staticmethod
    def _body(response: Response, mime: str) -> dict[str, Any]:
        try:
            raw = response.body()
        except PlaywrightError:
            return {"_jkuhubNoBody": True}
        if len(raw) > MAX_TEXT_BYTES:
            return {"size": len(raw), "_jkuhubDropped": "too large"}
        m = _CHARSET.search(mime)
        encoding = m.group(1) if m else "utf-8"
        try:
            text = raw.decode(encoding, errors="replace")
        except LookupError:
            text = raw.decode("utf-8", errors="replace")
        return {"size": len(raw), "text": text}

    # -- output ---------------------------------------------------------------------------

    def _write(self, entry: dict[str, Any]) -> None:
        har = {"log": {"entries": [entry]}}
        redacted, self.terms = redact_har(har, self.terms)  # learns from the raw entry first
        self._fh.write(json.dumps(redacted["log"]["entries"][0], ensure_ascii=False) + "\n")
        self._fh.flush()
        self.count += 1

    def _write_error(self, request: Request, exc: Exception) -> None:
        entry = {
            "startedDateTime": _iso(None),
            "request": {"method": request.method, "url": request.url, "headers": []},
            "response": {"status": 0, "headers": [], "content": {}},
            "_recorderError": type(exc).__name__,
        }
        self._write(entry)


def to_har(jsonl: Path, har_path: Path, pii_terms: set[str]) -> int:
    """Convert the JSONL log to a HAR file, re-scrubbing with the final PII term set."""
    entries = [json.loads(line) for line in jsonl.read_text(encoding="utf-8").splitlines() if line]
    har = {"log": {"version": "1.2", "creator": {"name": "jku-hub netlog"}, "entries": entries}}
    redacted, _ = redact_har(har, pii_terms)
    har_path.write_text(json.dumps(redacted, ensure_ascii=False), encoding="utf-8")
    return len(entries)

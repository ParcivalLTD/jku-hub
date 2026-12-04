"""Integration test: the recorder must survive never-ending responses and redact before writing.

A page holds an event stream open while the recorder finishes. This does NOT reproduce the
2026-11-27 capture hang (Playwright's own recorder also closes fine here); it only checks that
this recorder loses nothing. Local HTTP server and headless Chromium; no access to JKU.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from tools.recon.netlog import NetLog, to_har

USERNAME = "k01234567"
PASSWORD = "Pw-Never-On-Disk-42"
TOKEN = "Tok9x8c7v6b5n4m3q2w1e0r9t8"

PAGE = f"""<!doctype html><html><body><script>
fetch('/api/data?token={TOKEN}');
fetch('/api/login', {{method: 'POST', headers: {{'Content-Type': 'application/x-www-form-urlencoded'}},
                     body: 'j_username={USERNAME}&j_password={PASSWORD}'}});
new EventSource('/stream');
</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def _send(self, body: str, mime: str) -> None:
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Set-Cookie", "SessionCookie=abcdef123456; HttpOnly")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/page.html":
            self._send(PAGE, "text/html; charset=utf-8")
        elif self.path.startswith("/api/data"):
            self._send(
                json.dumps({"username": USERNAME, "courses": [{"id": 1}]}), "application/json"
            )
        elif self.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b"data: hello\n\n")
            self.wfile.flush()
            try:
                while True:  # never finishes, like a live notification feed
                    time.sleep(0.5)
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
            except OSError:
                return
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        self._send('{"ok":true}', "application/json")


@pytest.fixture
def server() -> Iterator[str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_records_redacts_and_never_hangs(server: str, tmp_path: Path) -> None:
    jsonl = tmp_path / "capture.redacted.jsonl"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        netlog = NetLog(jsonl, set())
        netlog.attach(context)
        page = context.new_page()
        page.goto(f"{server}/page.html")
        page.wait_for_timeout(2000)
        netlog.detach(context)
        netlog.close()

        on_disk = jsonl.read_text(encoding="utf-8")
        started = time.monotonic()
        browser.close()  # must not block on the open event stream
        assert time.monotonic() - started < 15

    # Secrets never touch the disk. The username may appear in the temporary JSONL in pages
    # logged before the login POST revealed it; the final HAR scrub below removes it.
    for secret in (PASSWORD, TOKEN, "abcdef123456"):
        assert secret not in on_disk, f"{secret!r} reached the disk"

    entries = [json.loads(line) for line in on_disk.splitlines()]
    urls = {e["request"]["url"].split("?")[0].rsplit("/", 1)[-1]: e for e in entries}
    assert {"page.html", "data", "login", "stream"} <= set(urls)
    assert urls["stream"].get("_jkuhubStreaming") is True
    assert "j_password=" in urls["login"]["request"]["postData"]["text"]
    assert json.loads(urls["data"]["response"]["content"]["text"])["courses"] == [{"id": 1}]
    assert netlog.terms >= {USERNAME, "01234567"}

    har = tmp_path / "capture.redacted.har"
    assert to_har(jsonl, har, netlog.terms) == len(entries)
    assert USERNAME not in har.read_text(encoding="utf-8")

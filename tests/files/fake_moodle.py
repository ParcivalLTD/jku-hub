"""A made-up Moodle course for the download tests (httpx.MockTransport; no network).

Course 7 has, in page order: a resource "Folie 1" (cmid 11), a folder "Übungen" (cmid 12) with
two files, a resource whose file is gone (cmid 13), a folder shown inline (cmid 14), a quiz
(cmid 15, never opened) and a hidden resource (cmid 16, not available to the user).
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx

from backend.core.http import PoliteClient

FIXTURES = Path(__file__).parents[1] / "fixtures" / "moodle"
ROOT = "https://moodle.jku.at"


def cm(cmid: int, name: str, module: str, *, uservisible: bool = True) -> dict[str, Any]:
    return {
        "id": cmid,
        "sectionid": 1,
        "name": name,
        "module": module,
        "visible": True,
        "uservisible": uservisible,
        "url": f"{ROOT}/mod/{module}/view.php?id={cmid}",
    }


@dataclass
class FakeMoodle:
    logged_in: bool = True
    activities: list[dict[str, Any]] = field(
        default_factory=lambda: [
            cm(11, "Folie 1", "resource"),
            cm(12, "Übungen", "folder"),
            cm(13, "Verschollen", "resource"),
            cm(14, "Inline-Ordner", "folder"),
            cm(15, "Quiz 1", "quiz"),
            cm(16, "Versteckt", "resource", uservisible=False),
        ]
    )
    # pluginfile path (after /pluginfile.php) -> bytes
    files: dict[str, bytes] = field(
        default_factory=lambda: {
            "/99/mod_resource/content/3/Folie%201.pdf": b"%PDF folie 1",
            "/98/mod_folder/content/0/Blatt%201.pdf": b"%PDF blatt 1",
            "/98/mod_folder/content/0/L%C3%B6sungen/Blatt%201%20L%C3%B6sung.pdf": b"%PDF loesung",
        }
    )
    # resource cmid -> pluginfile path it redirects to (None: shows a page, no file)
    resources: dict[int, str | None] = field(
        default_factory=lambda: {11: "/99/mod_resource/content/3/Folie%201.pdf", 13: None}
    )
    # folder cmid -> pluginfile paths listed (None: inline, redirects to the course page)
    folders: dict[int, list[str] | None] = field(
        default_factory=lambda: {
            12: [
                "/98/mod_folder/content/0/Blatt%201.pdf",
                "/98/mod_folder/content/0/L%C3%B6sungen/Blatt%201%20L%C3%B6sung.pdf",
            ],
            14: None,
        }
    )
    views: list[str] = field(default_factory=list)  # "resource:11", "folder:12"
    requests: list[str] = field(default_factory=list)
    on_view: Any = None  # called with the view name before answering (tests: stop, block)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def handle(self, request: httpx.Request) -> httpx.Response:
        # raw (still percent-encoded) path, as Moodle sees it
        path = request.url.raw_path.decode("ascii").split("?", 1)[0]
        query = parse_qs(request.url.query.decode())
        with self.lock:
            self.requests.append(f"{request.method} {path}")
        if path == "/my/":
            page = "dashboard_logged_in.html" if self.logged_in else "dashboard_guest.html"
            return httpx.Response(200, text=(FIXTURES / page).read_text(encoding="utf-8"))
        if path == "/lib/ajax/service.php":
            state = {
                "course": {"id": 7},
                "section": [
                    {
                        "id": 1,
                        "number": 0,
                        "title": "Allgemeines",
                        "visible": True,
                        "cmlist": [a["id"] for a in self.activities],
                    }
                ],
                "cm": self.activities,
            }
            return httpx.Response(200, json=[{"error": False, "data": json.dumps(state)}])
        if path in ("/mod/resource/view.php", "/mod/folder/view.php"):
            module = path.split("/")[2]
            cmid = int(query["id"][0])
            with self.lock:
                self.views.append(f"{module}:{cmid}")
            if self.on_view is not None:
                self.on_view(f"{module}:{cmid}")
            if module == "resource":
                target = self.resources.get(cmid)
                if target is None:
                    return httpx.Response(200, text="<html><p>Datei nicht gefunden</p></html>")
                return httpx.Response(303, headers={"location": f"{ROOT}/pluginfile.php{target}"})
            listed = self.folders.get(cmid)
            if listed is None:
                return httpx.Response(303, headers={"location": f"{ROOT}/course/view.php?id=7"})
            links = "".join(
                f'<li><a href="{ROOT}/pluginfile.php{p}?forcedownload=1">x</a></li>' for p in listed
            )
            intro = '<img src="/pluginfile.php/98/mod_folder/intro/bild.png">'
            other = '<a href="https://evil.example/pluginfile.php/98/mod_folder/content/0/x.pdf">'
            return httpx.Response(200, text=f"<html>{intro}{other}x</a><ul>{links}</ul></html>")
        if path.startswith("/pluginfile.php/"):
            body = self.files.get(path.removeprefix("/pluginfile.php"))
            if body is None:
                return httpx.Response(404)
            return httpx.Response(200, content=body, headers={"content-type": "application/pdf"})
        return httpx.Response(404)

    def client(self, *, activity_views: bool = True) -> PoliteClient:
        return PoliteClient(
            transport=httpx.MockTransport(self.handle),
            min_interval_s=0,
            jitter_s=0,
            max_retries=0,
            sleep=lambda _: None,
            activity_views=activity_views,
        )

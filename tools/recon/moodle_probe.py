"""Phase 0 probe: which Moodle access rungs work for this account?

Uses the encrypted session from ``tools.recon.capture`` (you must have logged in to Moodle
during the capture). Read-only, a few requests, 2 s apart:

Rung 1, Web Services token via the mobile-app SSO launch:
    GET <wwwroot>/admin/tool/mobile/launch.php?service=moodle_mobile_app&passport=<rnd>&urlscheme=moodlemobile
    -> 303 Location: moodlemobile://token=<base64(md5(wwwroot+passport):::token[:::privatetoken])>
    The token is verified against the passport, stored encrypted, and then used for a handful of
    read-only WS calls. This is the same thing the official Moodle app does when you log in.
Rung 2, session cookie + AJAX (``/lib/ajax/service.php?sesskey=...``), as the web UI does.
Rung 3, calendar export page (inspected only, no URL generated).

Output: ``<data_dir>/recon/moodle-probe-<host>.md`` with statuses, response *shapes*, and the
full list of WS functions the token may call. No titles, names or token values are written.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import secrets as pysecrets
import time
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import APIRequestContext, sync_playwright

from backend.core.paths import recon_dir
from backend.core.secrets import add_pii_terms, get_json, get_pii_terms, put_json
from tools.recon.capture import STORAGE_STATE_SECRET
from tools.recon.har_redact import scrubber
from tools.recon.har_summary import Shaper

DELAY_S = 2.0
_SESSKEY_RE = re.compile(r'"sesskey"\s*:\s*"([^"]+)"')


class Probe:
    def __init__(self, ctx: APIRequestContext, wwwroot: str) -> None:
        self.ctx = ctx
        self.wwwroot = wwwroot.rstrip("/")
        self.lines: list[str] = []
        self.shaper = Shaper(scrubber(get_pii_terms()))
        self._last = 0.0

    def _pace(self) -> None:
        wait = DELAY_S - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def log(self, text: str = "") -> None:
        self.lines.append(text)
        print(text)

    def shape_block(self, obj: Any) -> None:
        self.lines += ["```json", json.dumps(self.shaper.json_shape(obj), indent=1)[:5000], "```"]

    # -- rung 1 ---------------------------------------------------------------------------

    def ws_token(self) -> dict[str, str] | None:
        passport = str(pysecrets.randbelow(10**9))
        url = (
            f"{self.wwwroot}/admin/tool/mobile/launch.php"
            f"?service=moodle_mobile_app&passport={passport}&urlscheme=moodlemobile"
        )
        self._pace()
        res = self.ctx.get(url, max_redirects=0)
        location = res.headers.get("location", "")
        scheme = location.split("://", 1)[0] if "://" in location else location[:40]
        self.log(f"- launch.php: HTTP {res.status}, Location scheme/target: `{scheme}`")
        if not location.startswith("moodlemobile://token="):
            if "login" in location:
                self.log(
                    "  - redirected to login: the captured Moodle session is not logged in or expired"
                )
            elif res.status == 200:
                self.log(f"  - page instead of redirect; title: `{_title(res.text())}`")
            return None
        decoded = base64.b64decode(location.split("token=", 1)[1]).decode()
        parts = decoded.split(":::")
        expected = hashlib.md5((self.wwwroot + passport).encode()).hexdigest()  # noqa: S324 (Moodle's scheme)
        signature_ok = parts[0] == expected
        self.log(
            f"  - token payload has {len(parts)} parts; signature matches md5(wwwroot+passport): {signature_ok}; "
            f"privatetoken present: {len(parts) > 2}"
        )
        if not signature_ok or len(parts) < 2:
            return None
        creds = {"wwwroot": self.wwwroot, "token": parts[1]}
        if len(parts) > 2:
            creds["privatetoken"] = parts[2]
        put_json(f"moodle-ws-{urlsplit(self.wwwroot).netloc}", creds)
        self.log("  - token stored encrypted")
        return creds

    def ws_call(self, token: str, function: str, **params: Any) -> Any:
        self._pace()
        form: dict[str, str | float | bool] = {
            "wstoken": token,
            "wsfunction": function,
            "moodlewsrestformat": "json",
        }
        form.update({k: str(v) for k, v in _flatten(params).items()})
        res = self.ctx.post(f"{self.wwwroot}/webservice/rest/server.php", form=form)
        body = res.json() if "json" in res.headers.get("content-type", "") else None
        if isinstance(body, dict) and "exception" in body:
            self.log(f"- `{function}`: HTTP {res.status}, exception `{body.get('errorcode')}`")
            return None
        self.log(f"- `{function}`: HTTP {res.status}, OK")
        return body

    def rung1(self) -> None:
        self.log("## Rung 1: Web Services token via mobile SSO launch")
        self.log()
        creds = self.ws_token() or get_json(f"moodle-ws-{urlsplit(self.wwwroot).netloc}")
        if not creds:
            self.log("- no token: rung 1 unavailable")
            return
        token = creds["token"]
        info = self.ws_call(token, "core_webservice_get_site_info")
        if not info:
            return
        add_pii_terms(
            {str(info.get(k, "")) for k in ("username", "firstname", "lastname", "fullname")}
        )
        self.shaper = Shaper(scrubber(get_pii_terms()))
        functions = sorted(f["name"] for f in info.get("functions", []))
        self.log(
            f"  - release `{info.get('release')}`, version `{info.get('version')}`, "
            f"downloadfiles={info.get('downloadfiles')}, functions available: {len(functions)}"
        )
        (recon_dir() / f"moodle-ws-functions-{urlsplit(self.wwwroot).netloc}.txt").write_text(
            "\n".join(functions), encoding="utf-8"
        )
        userid = info.get("userid")
        now = int(time.time())
        calls: list[tuple[str, dict[str, Any]]] = [
            ("core_enrol_get_users_courses", {"userid": userid}),
            (
                "core_calendar_get_action_events_by_timesort",
                {"timesortfrom": now - 86400, "limitnum": 50},
            ),
            ("mod_assign_get_assignments", {}),
            ("message_popup_get_popup_notifications", {"useridto": userid, "limit": 20}),
        ]
        courses = None
        for fn, params in calls:
            if fn not in functions:
                self.log(f"- `{fn}`: not in the token's function list")
                continue
            body = self.ws_call(token, fn, **params)
            if body is not None:
                self.shape_block(body)
                if fn == "core_enrol_get_users_courses":
                    courses = body
        if courses and "core_course_get_contents" in functions:
            body = self.ws_call(token, "core_course_get_contents", courseid=courses[0]["id"])
            if body is not None:
                self.shape_block(body)
        if courses and "gradereport_user_get_grade_items" in functions:
            body = self.ws_call(
                token, "gradereport_user_get_grade_items", courseid=courses[0]["id"], userid=userid
            )
            if body is not None:
                self.shape_block(body)

    # -- rung 2 + 3 -----------------------------------------------------------------------

    def rung2(self) -> None:
        self.log("")
        self.log("## Rung 2: session cookie + AJAX service")
        self.log()
        self._pace()
        res = self.ctx.get(f"{self.wwwroot}/my/", max_redirects=0)
        html = res.text() if res.status == 200 else ""
        m = _SESSKEY_RE.search(html)
        # Guest access is enabled at JKU, so a guest session also has a sesskey. Only a real
        # login shows the logout link in the user menu.
        logged_in = "/login/logout.php?sesskey=" in html
        self.log(
            f"- GET /my/: HTTP {res.status}; sesskey found: {bool(m)}; "
            f"logged in (not guest): {logged_in}"
        )
        if not m or not logged_in:
            self.log("  - no authenticated Moodle session in the capture: rung 2 not testable")
            return
        fn = "core_course_get_enrolled_courses_by_timeline_classification"
        payload = [
            {
                "index": 0,
                "methodname": fn,
                "args": {"offset": 0, "limit": 0, "classification": "all", "sort": "fullname"},
            }
        ]
        self._pace()
        res = self.ctx.post(
            f"{self.wwwroot}/lib/ajax/service.php?sesskey={m.group(1)}&info={fn}",
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        body = res.json()
        ok = isinstance(body, list) and body and not body[0].get("error")
        self.log(f"- `{fn}` via AJAX: HTTP {res.status}, ok: {bool(ok)}")
        if ok:
            self.shape_block(body[0].get("data"))

    def rung3(self) -> None:
        self.log("")
        self.log("## Rung 3: calendar export page")
        self.log()
        self._pace()
        res = self.ctx.get(f"{self.wwwroot}/calendar/export.php", max_redirects=0)
        self.log(
            f"- GET /calendar/export.php: HTTP {res.status}, title `{_title(res.text()) if res.status == 200 else ''}`"
        )
        if res.status == 200:
            html = self.shaper.html_shape(res.text(), f"{self.wwwroot}/calendar/export.php")
            self.lines += ["```json", json.dumps({"forms": html["forms"]}, indent=1), "```"]


def _flatten(params: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in params.items():
        name = f"{prefix}[{key}]" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, name))
        elif isinstance(value, list):
            for i, item in enumerate(value):
                flat.update(_flatten({str(i): item}, name))
        elif value is not None:
            flat[name] = value
    return flat


def _title(html: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return scrubber(get_pii_terms()).scrub_pii(m.group(1).strip())[:80] if m else ""


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--wwwroot", default="https://moodle.jku.at")
    args = ap.parse_args()
    state = get_json(STORAGE_STATE_SECRET)
    if not state:
        raise SystemExit("no captured session: run `python -m tools.recon.capture` first")
    with sync_playwright() as p:
        ctx = p.request.new_context(storage_state=state)
        probe = Probe(ctx, args.wwwroot)
        probe.log(f"# Moodle probe: {args.wwwroot}")
        probe.log()
        probe.rung1()
        probe.rung2()
        probe.rung3()
        ctx.dispose()
    out = recon_dir() / f"moodle-probe-{urlsplit(args.wwwroot).netloc}.md"
    out.write_text("\n".join(probe.lines), encoding="utf-8")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

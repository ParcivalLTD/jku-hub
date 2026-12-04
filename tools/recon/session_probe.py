"""Phase 0 probe: do browser-session cookies work in a plain httpx client?

This is the core architecture assumption: Playwright logs in, then cookies are exported to
``httpx`` for all data requests. One read-only request per system, 2 s apart, using the
encrypted session from ``tools.recon.capture``. Prints status, content type and *shape* only.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from backend.core.secrets import get_json, get_pii_terms
from tools.recon.capture import STORAGE_STATE_SECRET
from tools.recon.har_redact import scrubber
from tools.recon.har_summary import Shaper

_SESSKEY_RE = re.compile(r'"sesskey"\s*:\s*"([^"]+)"')


def cookies_from_storage_state(state: dict[str, Any]) -> httpx.Cookies:
    jar = httpx.Cookies()
    for c in state.get("cookies", []):
        jar.set(c["name"], c["value"], domain=c["domain"], path=c.get("path", "/"))
    return jar


def main() -> None:
    state = get_json(STORAGE_STATE_SECRET)
    if not state:
        raise SystemExit("no captured session: run `python -m tools.recon.capture` first")
    shaper = Shaper(scrubber(get_pii_terms()))
    headers = {"User-Agent": "jku-hub/0.0.1 (personal, read-only)"}
    with httpx.Client(
        cookies=cookies_from_storage_state(state), headers=headers, timeout=20
    ) as client:
        # myJKU: JSON API with the Shibboleth SP cookie
        r = client.get("https://my.jku.at/api2/calendar/cockpit/termInfo")
        is_json = "json" in r.headers.get("content-type", "")
        print(f"myJKU termInfo: HTTP {r.status_code}, json={is_json}")
        if is_json:
            print("  " + json.dumps(shaper.json_shape(r.json())))
        time.sleep(2)

        # Moodle: sesskey from /my/, then one AJAX read
        r = client.get("https://moodle.jku.at/my/")
        m = _SESSKEY_RE.search(r.text)
        logged_in = "/login/logout.php?sesskey=" in r.text
        print(f"Moodle /my/: HTTP {r.status_code}, sesskey={bool(m)}, logged_in={logged_in}")
        if m and logged_in:
            time.sleep(2)
            fn = "core_course_get_enrolled_courses_by_timeline_classification"
            payload = [
                {
                    "index": 0,
                    "methodname": fn,
                    "args": {
                        "offset": 0,
                        "limit": 0,
                        "classification": "inprogress",
                        "sort": "fullname",
                    },
                }
            ]
            r = client.post(
                f"https://moodle.jku.at/lib/ajax/service.php?sesskey={m.group(1)}&info={fn}",
                json=payload,
            )
            body = r.json()
            ok = isinstance(body, list) and body and not body[0].get("error")
            print(f"Moodle AJAX {fn}: HTTP {r.status_code}, ok={bool(ok)}")
            if ok:
                print("  " + json.dumps(shaper.json_shape(body[0]["data"]))[:700])
        time.sleep(2)

        # KUSSS: grades page with the KUSSS session cookies
        r = client.get("https://www.kusss.jku.at/kusss/gradeinfo.action", follow_redirects=False)
        print(
            f"KUSSS gradeinfo: HTTP {r.status_code}, charset={r.charset_encoding}, "
            f"title_ok={'Notenauskunft' in r.text}, redirect_to_idp={'shibboleth' in r.headers.get('location', '')}"
        )


if __name__ == "__main__":
    main()

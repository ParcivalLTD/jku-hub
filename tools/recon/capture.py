"""Phase 0 capture: a headed Chromium window where *you* log in and click through JKU pages.

Usage:  python -m tools.recon.capture [--timeout-min 90]

The tool never types or sees your password. It records a HAR of everything you do in that
window. When you click "Finish capture" in the JKU Hub tab (or close that tab) it:

1. saves the browser session (cookies + storage) Fernet-encrypted, for the follow-up probes;
2. redacts the HAR (passwords, cookies, tokens, SAML, your username + matriculation number);
3. deletes the raw HAR and writes ``summary.md`` / ``summary.json`` next to the redacted HAR.

Output goes to ``<data_dir>/recon/<timestamp>/`` (outside the repo). Only paths and counts are
printed, never values.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Browser, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from backend.core.paths import recon_dir
from backend.core.secrets import add_pii_terms, get_pii_terms, put_json
from tools.recon.har_summary import summarize
from tools.recon.netlog import NetLog, to_har

STORAGE_STATE_SECRET = "recon-storage-state"  # noqa: S105 (a blob name, not a secret)

CHECKLIST_HTML = """
<!doctype html><html><head><meta charset="utf-8"><title>JKU Hub · recon capture</title>
<style>
 body{font:15px/1.5 system-ui,sans-serif;max-width:860px;margin:32px auto;padding:0 20px;color:#1d1d1f}
 h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:22px 0 6px}
 .muted{color:#666} ol{padding-left:22px} li{margin:3px 0}
 a{color:#0b57d0} .warn{background:#fff4e5;border:1px solid #f0c36d;padding:10px 14px;border-radius:8px}
 button{font:inherit;font-weight:600;padding:10px 18px;border-radius:8px;border:0;background:#0b57d0;color:#fff;cursor:pointer}
 #done{display:none;color:#137333;font-weight:600}
</style></head><body>
<h1>JKU Hub · recon capture</h1>
<p class="muted">Everything you do in this window is recorded (HAR) so the endpoints can be documented.
Passwords, cookies, tokens, your username and matriculation number are redacted before anything reads it.</p>
<p class="warn"><b>Read-only, please.</b> Look, don't act: no course or exam (de)registration, no quiz attempts,
no submissions, no forum posts. Open each link in a new tab (middle-click) and keep this tab open.</p>
__CHECKLIST__
<p><button onclick="window.__jkuHubDone=true;this.style.display='none';document.getElementById('done').style.display='block'">
Finish capture</button></p>
<p id="done">Saving and redacting… the window closes by itself.</p>
</body></html>
"""

DEFAULT_CHECKLIST = """
<h2>1 · Moodle</h2>
<ol>
 <li><a href="https://moodle.jku.at/" target="_blank">moodle.jku.at</a>: log in (SSO). Dashboard and timeline block.</li>
 <li>My courses, then one course page; open an assignment and a quiz <i>intro</i> page (don't start it).</li>
 <li>The course's announcements forum, one discussion, the Grades page, notifications (bell).</li>
 <li>Calendar, then Export calendar (just look at the page).</li>
</ol>
<h2>2 · KUSSS</h2>
<ol>
 <li><a href="https://www.kusss.jku.at/" target="_blank">www.kusss.jku.at</a>: log in.</li>
 <li>Timetable / Stundenplan and the calendar subscription (iCal) section.</li>
 <li>My courses (Meine LVAs), one course detail page, grades (Noten), exams (Prüfungen, just view).</li>
 <li>Study handbook / curriculum, personal data or study program page (shows your Studienplan).</li>
</ol>
<h2>3 · myJKU</h2>
<ol>
 <li><a href="https://my.jku.at/" target="_blank">my.jku.at</a>: log in. Let the Cockpit load fully.</li>
 <li>Meine Woche: step one week back and one week forward.</li>
 <li>Bell icon: open the list and scroll once. Then its gear icon: look only, <b>don't toggle anything</b>.</li>
 <li>Kalender: switch month/week view, move one month ahead. Kalender-Abo: look only, <b>don't create or reset the link</b>.</li>
 <li>LVAs (my courses): switch the semester dropdown to a past term. Open one course and click <b>every tab</b>.</li>
 <li>Prüfungen: list + one exam detail. <b>No Anmelden/Abmelden.</b></li>
 <li>Noten, ECTS / Studienfortschritt / Fächer, Meine Dokumente (open the pages, no need to save PDFs).</li>
 <li>Optional: leave the Cockpit open for a few minutes so any polling shows up.</li>
</ol>
<p class="warn"><b>Don't log out</b> of anything before clicking Finish: the follow-up probes reuse this session.</p>
"""


def launch_browser(p: Playwright, *, headless: bool) -> Browser:
    """Start a Chromium-family browser with a fresh, throwaway profile.

    Order: Playwright's bundled Chromium, then the installed (signed) Google Chrome, then Edge.
    On machines whose application-control policy blocks unsigned executables, the bundled
    build fails with "spawn UNKNOWN" / "Permission denied", and the signed browsers still work.
    The user's own browser profile is never used.
    """
    errors: list[str] = []
    for channel in (None, "chrome", "msedge"):
        try:
            browser = p.chromium.launch(
                headless=headless, channel=channel, args=["--start-maximized"]
            )
        except PlaywrightError as exc:
            errors.append(f"{channel or 'bundled chromium'}: {str(exc).splitlines()[0]}")
            continue
        print(f"browser: {channel or 'bundled chromium'} {browser.version}")
        return browser
    raise SystemExit("could not start any Chromium-family browser:\n  " + "\n  ".join(errors))


def _wait_until_finished(control: Page, sentinel: Path, timeout_s: float) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if sentinel.exists():
            return "sentinel file"
        if control.is_closed():
            return "control tab closed"
        try:
            if control.evaluate("() => window.__jkuHubDone === true"):
                return "finish button"
            control.wait_for_timeout(1000)
        except PlaywrightError:
            if control.is_closed():
                return "control tab closed"
            time.sleep(1)
    return "timeout"


def _finalize(netlog: NetLog, out_dir: Path) -> None:
    add_pii_terms(netlog.terms)
    har_path = out_dir / "capture.redacted.har"
    entries = to_har(netlog.path, har_path, get_pii_terms())
    netlog.path.unlink()
    md, data = summarize([har_path], get_pii_terms())
    (out_dir / "summary.md").write_text(md, encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(f"entries: {entries}, endpoints: {len(data['endpoints'])}")
    print(f"redacted HAR: {har_path}")
    print(f"summary:      {out_dir / 'summary.md'}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--timeout-min", type=float, default=90)
    ap.add_argument("--checklist", type=Path, help="HTML fragment replacing the default checklist")
    ap.add_argument("--headless", action="store_true", help=argparse.SUPPRESS)  # smoke tests only
    args = ap.parse_args()

    out_dir = recon_dir() / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True)
    sentinel = out_dir / "DONE"
    checklist = args.checklist.read_text(encoding="utf-8") if args.checklist else DEFAULT_CHECKLIST
    print(f"capture dir: {out_dir}")
    print(f"to finish without the button: create {sentinel}")

    with sync_playwright() as p:
        browser = launch_browser(p, headless=args.headless)
        context = browser.new_context(no_viewport=True, timezone_id="Europe/Vienna")
        netlog = NetLog(out_dir / "capture.redacted.jsonl", get_pii_terms())
        netlog.attach(context)
        control = context.new_page()
        control.set_content(CHECKLIST_HTML.replace("__CHECKLIST__", checklist))
        reason = _wait_until_finished(control, sentinel, args.timeout_min * 60)
        print(f"finishing ({reason}), {netlog.count} requests recorded")
        if browser.is_connected():
            netlog.detach(context)
            put_json(STORAGE_STATE_SECRET, context.storage_state())
            print("session saved (encrypted)")
        netlog.close()
        # Everything is on disk before the browser is touched again, so a hanging close
        # can no longer lose the capture.
        _finalize(netlog, out_dir)
        if browser.is_connected():
            browser.close()


if __name__ == "__main__":
    main()

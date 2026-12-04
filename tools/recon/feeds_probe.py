"""Phase 0 probe: tokenized calendar feeds (KUSSS iCal subscription, Moodle calendar export).

Uses the encrypted session from ``tools.recon.capture``. Read-only, about six requests, 2 s apart:

KUSSS: GET ical-multi-form-sz.action (session) and extract the *existing* subscription link(s).
       Never creates or resets a link. If none exists, it says so and stops.
Moodle: GET calendar/export.php, then submit the export form exactly as the web UI's "Export"
       button does. Moodle derives the URL from a hash and stores nothing; the 303 Location is
       the tokenized export_execute.php URL.

Both URLs are stored Fernet-encrypted (``kusss-ical-urls``, ``moodle-ical-url``), then fetched
once **without cookies** to prove token-only access. Output is structure only: event counts,
property names, STATUS/SEQUENCE distributions, UID prefixes, SUMMARY part counts, room examples.
"""

from __future__ import annotations

import argparse
import html
import re
import time
from collections import Counter
from typing import Any

from playwright.sync_api import APIRequestContext, sync_playwright

from backend.core.paths import recon_dir
from backend.core.secrets import get_json, get_pii_terms, put_json
from tools.recon.capture import STORAGE_STATE_SECRET
from tools.recon.har_redact import scrubber

KUSSS = "https://www.kusss.jku.at/kusss"
MOODLE = "https://moodle.jku.at"
DELAY_S = 2.0
_KUSSS_FEED_RE = re.compile(
    r"https://www\.kusss\.jku\.at/kusss/published-calendar\.action\?[^\"'<>\s]+"
)
_SESSKEY_RE = re.compile(r'"sesskey"\s*:\s*"([^"]+)"')


class Pacer:
    def __init__(self) -> None:
        self._last = 0.0

    def wait(self) -> None:
        delta = DELAY_S - (time.monotonic() - self._last)
        if delta > 0:
            time.sleep(delta)
        self._last = time.monotonic()


def ics_structure(text: str) -> dict[str, Any]:
    scrub = scrubber(get_pii_terms())
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    props: Counter[str] = Counter()
    status: Counter[str] = Counter()
    sequence: Counter[str] = Counter()
    uid_prefix: Counter[str] = Counter()
    summary_parts: Counter[int] = Counter()
    categories: Counter[str] = Counter()
    tzids: Counter[str] = Counter()
    locations: list[str] = []
    dtstarts: list[str] = []
    events = 0
    in_event = False
    for line in unfolded.splitlines():
        name, _, value = line.partition(":")
        key = name.split(";", 1)[0].upper()
        if line == "BEGIN:VEVENT":
            events += 1
            in_event = True
        elif line == "END:VEVENT":
            in_event = False
        props[key] += 1
        if "TZID=" in name:
            tzids[name.split("TZID=", 1)[1].split(";")[0]] += 1
        if not in_event:
            continue
        if key == "STATUS":
            status[value] += 1
        elif key == "SEQUENCE":
            sequence[value] += 1
        elif key == "UID":
            uid_prefix[re.sub(r"[0-9a-f-]{6,}.*$", "…", value, flags=re.I)[:60]] += 1
        elif key == "SUMMARY":
            summary_parts[len(value.split(" / "))] += 1
        elif key == "CATEGORIES":
            categories[scrub.scrub_pii(value)[:40]] += 1
        elif key == "LOCATION" and len(locations) < 10 and value not in locations:
            locations.append(scrub.scrub_pii(html.unescape(value))[:60])
        elif key == "DTSTART":
            dtstarts.append(value[:8])
    return {
        "events": events,
        "dtstart_range": [min(dtstarts), max(dtstarts)] if dtstarts else None,
        "properties": dict(props.most_common()),
        "STATUS": dict(status),
        "SEQUENCE": dict(sequence.most_common(8)),
        "UID_prefixes": dict(uid_prefix.most_common(6)),
        "SUMMARY_slash_parts": dict(summary_parts),
        "CATEGORIES": dict(categories.most_common(8)),
        "TZID": dict(tzids),
        "LOCATION_examples": locations,
    }


def fetch_without_cookies(api: APIRequestContext, url: str, pacer: Pacer) -> tuple[int, str, str]:
    pacer.wait()
    res = api.get(url, max_redirects=0)
    return res.status, res.headers.get("content-type", ""), res.text()


def probe_kusss(
    session: APIRequestContext, bare: APIRequestContext, pacer: Pacer, out: list[str]
) -> None:
    out += ["## KUSSS iCal subscription", ""]
    pacer.wait()
    res = session.get(f"{KUSSS}/ical-multi-form-sz.action", max_redirects=0)
    out.append(f"- GET ical-multi-form-sz.action (session): HTTP {res.status}")
    if res.status != 200:
        out.append("  - session expired or not logged in to KUSSS; cannot read the link")
        return
    urls = sorted({html.unescape(u) for u in _KUSSS_FEED_RE.findall(res.text())})
    out.append(f"- existing subscription links on the page: {len(urls)}")
    if not urls:
        out.append("  - none: a link must be created once in KUSSS by hand (not done by this tool)")
        return
    put_json("kusss-ical-urls", urls)
    out.append("  - stored encrypted as `kusss-ical-urls`")
    for i, url in enumerate(urls, 1):
        params = sorted(k for k in re.findall(r"[?&]([^=&]+)=", url))
        status, mime, text = fetch_without_cookies(bare, url, pacer)
        out.append(
            f"- link {i} (params {params}) fetched without cookies: HTTP {status}, `{mime}`, {len(text)} chars"
        )
        if status == 200 and text.startswith("BEGIN:VCALENDAR"):
            out += ["```json", _dump(ics_structure(text)), "```"]


def probe_moodle(
    session: APIRequestContext, bare: APIRequestContext, pacer: Pacer, out: list[str]
) -> None:
    out += ["", "## Moodle calendar export", ""]
    pacer.wait()
    res = session.get(f"{MOODLE}/calendar/export.php", max_redirects=0)
    page = res.text() if res.status == 200 else ""
    m = _SESSKEY_RE.search(page)
    logged_in = "/login/logout.php?sesskey=" in page
    out.append(
        f"- GET calendar/export.php: HTTP {res.status}, sesskey: {bool(m)}, logged in: {logged_in}"
    )
    if not (m and logged_in):
        out.append("  - Moodle session expired or guest; cannot generate the export URL")
        return
    form: dict[str, str | float | bool] = {
        "sesskey": m.group(1),
        "_qf__core_calendar_export_form": "1",
        "events[exportevents]": "all",
        "period[timeperiod]": "recentupcoming",
        "export": "Export",
    }
    pacer.wait()
    res = session.post(f"{MOODLE}/calendar/export.php", form=form, max_redirects=0)
    location = res.headers.get("location", "")
    out.append(
        f"- POST export form: HTTP {res.status}, redirects to export_execute.php: {'export_execute.php' in location}"
    )
    if "export_execute.php" not in location:
        return
    put_json("moodle-ical-url", location)
    params = sorted(k for k in re.findall(r"[?&]([^=&]+)=", location))
    out.append(f"  - stored encrypted as `moodle-ical-url` (params {params})")
    status, mime, text = fetch_without_cookies(bare, location, pacer)
    out.append(f"- export URL fetched without cookies: HTTP {status}, `{mime}`, {len(text)} chars")
    if status == 200 and text.startswith("BEGIN:VCALENDAR"):
        out += ["```json", _dump(ics_structure(text)), "```"]


def _dump(obj: Any) -> str:
    import json

    return json.dumps(obj, indent=1, ensure_ascii=False)


def main() -> None:
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    state = get_json(STORAGE_STATE_SECRET)
    if not state:
        raise SystemExit("no captured session: run `python -m tools.recon.capture` first")
    out = ["# Calendar feed probe", ""]
    pacer = Pacer()
    with sync_playwright() as p:
        session = p.request.new_context(storage_state=state)
        bare = p.request.new_context()  # no cookies at all
        probe_kusss(session, bare, pacer, out)
        probe_moodle(session, bare, pacer, out)
        session.dispose()
        bare.dispose()
    path = recon_dir() / "feeds-probe.md"
    path.write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))
    print(f"\nwrote {path}")


if __name__ == "__main__":
    main()

"""Find the tokenized calendar links once, with a logged-in session, and store them encrypted.

The calendar connectors do this by themselves as soon as a session exists.

KUSSS: reads the *existing* subscription link. It never creates or resets one.
Moodle: submits the same "export" form the web page uses; Moodle only computes a link.
"""

from __future__ import annotations

import html
import re
from urllib.parse import urljoin

from backend.connectors.base import AuthRequired, SetupNeeded, SourceChanged
from backend.connectors.moodle import parse
from backend.core.http import PoliteClient
from backend.core.secrets import get_json, put_json

KUSSS_SECRET = "kusss-ical-urls"  # noqa: S105 (blob name)
MOODLE_SECRET = "moodle-ical-url"  # noqa: S105 (blob name)

_KUSSS_LINK = re.compile(
    r"https://www\.kusss\.jku\.at/kusss/published-calendar\.action\?[^\"'<>\s]+"
)


def discover_kusss(http: PoliteClient) -> int:
    page = http.get(
        "https://www.kusss.jku.at/kusss/ical-multi-form-sz.action",
        connector="feeds",
        endpoint="kusss",
    )
    links = sorted({html.unescape(u) for u in _KUSSS_LINK.findall(page.text)})
    if links:
        put_json(KUSSS_SECRET, links)
    return len(links)


def discover_moodle(http: PoliteClient) -> None:
    url = "https://moodle.jku.at/calendar/export.php"
    page = http.get(url, connector="feeds", endpoint="moodle").text
    sesskey = parse.extract_sesskey(page)
    if not parse.is_logged_in(page) or sesskey is None:
        raise AuthRequired("the Moodle session has expired")
    form = {
        "sesskey": sesskey,
        "_qf__core_calendar_export_form": "1",
        "events[exportevents]": "all",
        "period[timeperiod]": "recentupcoming",
        "export": "Export",
    }
    response = http.post(
        url, connector="feeds", endpoint="moodle", data=form, follow_redirects=False
    )
    link = urljoin(url, response.headers.get("location", ""))
    if not link.startswith("https://moodle.jku.at/calendar/export_execute.php?"):
        raise SourceChanged("Moodle did not return a calendar export link")
    put_json(MOODLE_SECRET, link)


def kusss_links(http: PoliteClient) -> list[str]:
    """Stored links, or the existing ones from KUSSS (needs a session once)."""
    links = get_json(KUSSS_SECRET)
    if not links:
        if not discover_kusss(http):
            raise SetupNeeded(
                "KUSSS has no calendar link yet. Create one once in KUSSS under Terminexport, "
                "then sync again"
            )
        links = get_json(KUSSS_SECRET)
    return [str(link) for link in links or []]


def moodle_link(http: PoliteClient) -> str:
    link = get_json(MOODLE_SECRET)
    if not link:
        discover_moodle(http)
        link = get_json(MOODLE_SECRET)
    return str(link)

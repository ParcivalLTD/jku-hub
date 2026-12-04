"""What a course download opens in Moodle, and how the answers are read (docs/endpoints.md §9).

Verified in Moodle 5.1's source (public/mod/resource/view.php, public/mod/folder/view.php):

* ``/mod/resource/view.php?id=<cmid>&redirect=1`` logs "viewed", updates completion, then
  redirects a student to ``/pluginfile.php/<ctx>/mod_resource/content/<revision>/<file>``,
  whatever the resource's display setting.
* ``/mod/folder/view.php?id=<cmid>`` logs "viewed" and lists the files as
  ``/pluginfile.php/<ctx>/mod_folder/content/0/<path>/<file>`` links (fetching them logs nothing
  more). A folder shown inline redirects to the course page instead, which stays refused.

Page URLs are built from the activity's number only; links from Moodle's answers are accepted
only on Moodle's own host and only in the exact pluginfile shapes above.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser

from backend.connectors.base import AuthRequired, SourceChanged
from backend.connectors.moodle import parse
from backend.core.http import PoliteClient

WWWROOT = "https://moodle.jku.at"
CONNECTOR = "moodle-files"
FILE_MODULES = ("resource", "folder")
STATE = "core_courseformat_get_state"
_RESOURCE_FILE = re.compile(r"/pluginfile\.php/\d+/mod_resource/content/\d+/(.+)")
_FOLDER_FILE = re.compile(r"/pluginfile\.php/\d+/mod_folder/content/\d+/(.+)")


@dataclass(frozen=True, slots=True)
class Item:
    cmid: int
    name: str
    module: str  # "resource" | "folder"


def items(state: parse.CourseState) -> list[Item]:
    """Resources and folders this user may open, in the order of the course page."""
    order = {cm: n for n, cm in enumerate(x for s in state.sections for x in s.activity_ids)}
    found = [
        a
        for a in state.activities
        if a.module in FILE_MODULES and a.user_visible and a.url is not None
    ]
    found.sort(key=lambda a: (order.get(a.id, len(order)), a.id))
    return [Item(a.id, a.name, a.module) for a in found]


def course_state(http: PoliteClient, course_id: int, wwwroot: str = WWWROOT) -> parse.CourseState:
    """Read the course's activity list (Moodle updates "last access to course" here)."""
    page = http.get(f"{wwwroot}/my/", connector=CONNECTOR, endpoint="my")
    if not parse.is_logged_in(page.text):
        raise AuthRequired("the Moodle session has expired")
    sesskey = parse.extract_sesskey(page.text)
    if sesskey is None:
        raise SourceChanged("Moodle's dashboard no longer contains a sesskey")
    response = http.post(
        f"{wwwroot}/lib/ajax/service.php?sesskey={sesskey}&info={STATE}",
        connector=CONNECTOR,
        endpoint=STATE,
        json=parse.ajax_payload(STATE, {"courseid": course_id}),
    )
    try:
        payload: Any = response.json()
    except ValueError as exc:
        raise SourceChanged(f"Moodle {STATE}: the answer is not JSON") from exc
    return parse.parse_course_state(parse.unwrap_ajax(payload))


def resource_url(cmid: int, wwwroot: str = WWWROOT) -> str:
    return f"{wwwroot}/mod/resource/view.php?id={int(cmid)}&redirect=1"


def folder_url(cmid: int, wwwroot: str = WWWROOT) -> str:
    return f"{wwwroot}/mod/folder/view.php?id={int(cmid)}"


def _own(url: str, wwwroot: str) -> bool:
    parts, root = urlsplit(url), urlsplit(wwwroot)
    return parts.scheme == "https" and parts.netloc.lower() == root.netloc.lower()


def resource_file_name(final_url: str, wwwroot: str = WWWROOT) -> str | None:
    """The file name a resource redirected to, or None when it did not end at its file."""
    if not _own(final_url, wwwroot):
        return None
    match = _RESOURCE_FILE.fullmatch(urlsplit(final_url).path)
    if match is None:
        return None
    name = unquote(match.group(1).rsplit("/", 1)[-1])
    return name or None


def folder_files(html: str, page_url: str, wwwroot: str = WWWROOT) -> list[tuple[str, list[str]]]:
    """(URL, path segments inside the folder) of every file a folder page links to."""
    found: dict[str, tuple[str, list[str]]] = {}
    for node in LexborHTMLParser(html).css("a[href]"):
        href = node.attributes.get("href") or ""
        url = urljoin(page_url, href)
        if not _own(url, wwwroot):
            continue
        match = _FOLDER_FILE.fullmatch(urlsplit(url).path)
        if match is None:
            continue
        # split before decoding: an encoded "/" inside a name must not become a folder
        parts = [unquote(p) for p in match.group(1).split("/") if p]
        if parts:
            found.setdefault(urlsplit(url).path, (url, parts))
    return list(found.values())

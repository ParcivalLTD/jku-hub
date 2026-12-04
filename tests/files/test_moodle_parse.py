"""Unit tests for the pure parts of backend/files/moodle.py (no network, no database)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from backend.connectors.moodle import parse
from backend.files import moodle
from backend.files.moodle import Item

ROOT = "https://moodle.jku.at"


def cm(
    cmid: int,
    *,
    module: str = "resource",
    section: int = 1,
    uservisible: bool = True,
    with_url: bool = True,
) -> dict[str, Any]:
    url = f"{ROOT}/mod/{module}/view.php?id={cmid}" if with_url else None
    return {
        "id": cmid,
        "sectionid": section,
        "name": f"Activity {cmid}",
        "module": module,
        "visible": True,
        "uservisible": uservisible,
        "url": url,
    }


def section(sid: int, cmlist: list[int]) -> dict[str, Any]:
    return {
        "id": sid,
        "number": sid - 1,
        "title": f"Section {sid}",
        "visible": True,
        "cmlist": cmlist,
    }


def build(sections: list[dict[str, Any]], cms: list[dict[str, Any]]) -> parse.CourseState:
    raw = {"course": {"id": 7}, "section": sections, "cm": cms}
    return parse.parse_course_state(json.dumps(raw))


# --- items() ------------------------------------------------------------------------------------


def test_items_keeps_only_resources_and_folders() -> None:
    state = build(
        [section(1, [11, 12, 13, 14, 15])],
        [
            cm(11, module="resource"),
            cm(12, module="folder"),
            cm(13, module="quiz"),
            cm(14, module="assign"),
            cm(15, module="label", with_url=False),
        ],
    )
    assert [(i.cmid, i.module) for i in moodle.items(state)] == [(11, "resource"), (12, "folder")]


def test_items_skips_activities_not_visible_to_the_user() -> None:
    state = build(
        [section(1, [11, 12])],
        [cm(11), cm(12, uservisible=False)],
    )
    assert [i.cmid for i in moodle.items(state)] == [11]


def test_items_skips_activities_without_a_url() -> None:
    state = build(
        [section(1, [11, 12])],
        [cm(11), cm(12, with_url=False)],
    )
    assert [i.cmid for i in moodle.items(state)] == [11]


def test_items_order_follows_section_cmlists_not_the_cm_list() -> None:
    # cm list is in id order; the course page shows section 1 as [30, 11, 40] and section 2 as
    # [20, 50, 60]. 40 is a quiz and 50 is hidden from this user, so they drop out.
    state = build(
        [section(1, [30, 11, 40]), section(2, [20, 50, 60])],
        [
            cm(11),
            cm(20, section=2),
            cm(30),
            cm(40, module="quiz"),
            cm(50, section=2, uservisible=False),
            cm(60, section=2, with_url=False),  # in a cmlist, no url: dropped
        ],
    )
    assert [i.cmid for i in moodle.items(state)] == [30, 11, 20]


def test_items_puts_activities_missing_from_every_cmlist_last_ordered_by_id() -> None:
    state = build(
        [section(1, [30, 11])],
        [
            cm(75),  # not in any cmlist, listed first in the cm array on purpose
            cm(65, module="folder"),
            cm(30),
            cm(11),
        ],
    )
    items = moodle.items(state)
    assert [i.cmid for i in items] == [30, 11, 65, 75]
    assert items[2] == Item(65, "Activity 65", "folder")


def test_items_on_a_course_without_file_activities_is_empty() -> None:
    state = build([section(1, [40])], [cm(40, module="quiz")])
    assert moodle.items(state) == []


# --- URLs ---------------------------------------------------------------------------------------


def test_resource_url_points_at_view_with_redirect() -> None:
    assert moodle.resource_url(11) == "https://moodle.jku.at/mod/resource/view.php?id=11&redirect=1"


def test_folder_url_points_at_view() -> None:
    assert moodle.folder_url(12) == "https://moodle.jku.at/mod/folder/view.php?id=12"


def test_urls_use_custom_wwwroot() -> None:
    root = "https://moodle.example"
    assert moodle.resource_url(11, root) == (
        "https://moodle.example/mod/resource/view.php?id=11&redirect=1"
    )
    assert moodle.folder_url(12, root) == "https://moodle.example/mod/folder/view.php?id=12"


# --- resource_file_name() -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("final_url", "expected"),
    [
        (
            "https://moodle.jku.at/pluginfile.php/99/mod_resource/content/3/Folie%201.pdf",
            "Folie 1.pdf",
        ),
        (
            "https://moodle.jku.at/pluginfile.php/99/mod_resource/content/3/sub/Blatt.pdf",
            "Blatt.pdf",
        ),
        (
            "https://moodle.jku.at/pluginfile.php/99/mod_resource/content/3/Folie%201.pdf"
            "?forcedownload=1",
            "Folie 1.pdf",
        ),
    ],
)
def test_resource_file_name_is_the_last_segment_decoded(final_url: str, expected: str) -> None:
    assert moodle.resource_file_name(final_url) == expected


@pytest.mark.parametrize(
    "final_url",
    [
        # wrong scheme
        "http://moodle.jku.at/pluginfile.php/99/mod_resource/content/3/a.pdf",
        # another host
        "https://evil.example/pluginfile.php/99/mod_resource/content/3/a.pdf",
        # another port on the same host
        "https://moodle.jku.at:8443/pluginfile.php/99/mod_resource/content/3/a.pdf",
        # a folder file, not a resource file
        "https://moodle.jku.at/pluginfile.php/99/mod_folder/content/0/a.pdf",
        # the course page (refused by Moodle, never a file)
        "https://moodle.jku.at/course/view.php?id=7",
        # ends at a directory, no file name
        "https://moodle.jku.at/pluginfile.php/99/mod_resource/content/3/sub/",
        # non-numeric context id
        "https://moodle.jku.at/pluginfile.php/abc/mod_resource/content/3/a.pdf",
        # non-numeric revision
        "https://moodle.jku.at/pluginfile.php/99/mod_resource/content/rev/a.pdf",
    ],
)
def test_resource_file_name_is_none_for_anything_but_an_own_resource_file(final_url: str) -> None:
    assert moodle.resource_file_name(final_url) is None


# --- folder_files() -----------------------------------------------------------------------------

FOLDER_PAGE = "https://moodle.jku.at/mod/folder/view.php?id=12"
SOLUTIONS = (
    "https://moodle.jku.at/pluginfile.php/98/mod_folder/content/0/L%C3%B6sungen/Blatt%201.pdf"
)
FIRST = "https://moodle.jku.at/pluginfile.php/98/mod_folder/content/0/a.pdf?forcedownload=1"


def page(*links: str) -> str:
    return f"<html><body>{''.join(links)}</body></html>"


def test_folder_files_returns_relative_and_absolute_links_in_page_order() -> None:
    html = page(
        '<a href="/pluginfile.php/98/mod_folder/content/0/a.pdf?forcedownload=1">a</a>',
        f'<a href="{SOLUTIONS}">Blatt</a>',
    )
    assert moodle.folder_files(html, FOLDER_PAGE) == [
        (FIRST, ["a.pdf"]),
        (SOLUTIONS, ["Lösungen", "Blatt 1.pdf"]),
    ]


def test_folder_files_ignores_images_other_hosts_intros_resources_and_plain_text_links() -> None:
    html = page(
        '<img src="/pluginfile.php/98/mod_folder/content/0/intro.png">',
        '<a href="https://evil.example/pluginfile.php/98/mod_folder/content/0/b.pdf">x</a>',
        '<a href="/pluginfile.php/98/mod_folder/intro/readme.pdf">intro</a>',
        '<a href="/pluginfile.php/99/mod_resource/content/3/c.pdf">resource</a>',
        '<a name="anchor">no href</a>',
        '<a href="http://moodle.jku.at/pluginfile.php/98/mod_folder/content/0/d.pdf">http</a>',
        f'<a href="{FIRST}">a</a>',
    )
    assert moodle.folder_files(html, FOLDER_PAGE) == [(FIRST, ["a.pdf"])]


def test_folder_files_keeps_first_url_for_a_duplicated_path() -> None:
    html = page(
        '<a href="/pluginfile.php/98/mod_folder/content/0/a.pdf?forcedownload=1">one</a>',
        '<a href="/pluginfile.php/98/mod_folder/content/0/a.pdf">two</a>',
    )
    assert moodle.folder_files(html, FOLDER_PAGE) == [(FIRST, ["a.pdf"])]


def test_folder_files_keeps_an_encoded_slash_inside_one_segment() -> None:
    html = page('<a href="/pluginfile.php/98/mod_folder/content/0/a%2Fb.pdf">x</a>')
    assert moodle.folder_files(html, FOLDER_PAGE) == [
        ("https://moodle.jku.at/pluginfile.php/98/mod_folder/content/0/a%2Fb.pdf", ["a/b.pdf"])
    ]


def test_folder_files_drops_empty_segments_from_double_slashes() -> None:
    html = page('<a href="/pluginfile.php/98/mod_folder/content/0//x//y.pdf">x</a>')
    assert moodle.folder_files(html, FOLDER_PAGE) == [
        ("https://moodle.jku.at/pluginfile.php/98/mod_folder/content/0//x//y.pdf", ["x", "y.pdf"])
    ]


def test_folder_files_is_empty_for_a_page_without_file_links() -> None:
    html = page('<a href="/mod/folder/view.php?id=12">back</a>', "<p>Nothing here</p>")
    assert moodle.folder_files(html, FOLDER_PAGE) == []

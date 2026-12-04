"""Studienhandbuch course page parser (backend/connectors/curriculum/course_page.py).

The pages are made up; only their markup follows the Studienhandbuch.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.connectors.base import SourceChanged
from backend.connectors.curriculum.course_page import CourseInfo, parse_course_page

FIXTURES = Path(__file__).parents[1] / "fixtures" / "curriculum"
PAGE_ID = 900002


@pytest.fixture
def html() -> str:
    return (FIXTURES / "course_drachenkunde.html").read_text(encoding="utf-8")


def test_code_and_page_id(html: str) -> None:
    info = parse_course_page(html, PAGE_ID)
    assert isinstance(info, CourseInfo)
    assert info.page_id == PAGE_ID
    assert info.code == "DRK101"


def test_title_contains_the_course_name(html: str) -> None:
    assert parse_course_page(html, PAGE_ID).title.endswith("Drachenkunde 1")


def test_title_leaves_out_the_course_type(html: str) -> None:
    assert parse_course_page(html, PAGE_ID).title == "Drachenkunde 1"


def test_fields_come_in_page_order(html: str) -> None:
    info = parse_course_page(html, PAGE_ID)
    assert info.fields == (
        ("Umfang", "3,0 ECTS"),
        ("Typ", "UE"),
        ("Voraussetzungen", "Grundlagen der Drachenkunde\nFeuerlöschen für Anfänger"),
        ("Anmerkung", "Keine Voraussetzung im Sinne dieser Testseite"),
        ("Lernziele", "Feuer & Rauch verstehen\nZeile zwei"),
        ("Sommersemester", "Montag 10:00 bis 12:00"),
    )


def test_row_inside_nested_table_without_label_is_skipped(html: str) -> None:
    info = parse_course_page(html, PAGE_ID)
    assert "wird übersprungen" not in [text for _, text in info.fields]


def test_prerequisites_come_only_from_labels_with_voraussetzung(html: str) -> None:
    info = parse_course_page(html, PAGE_ID)
    # the "Anmerkung" text says "Voraussetzung" too, but its label does not
    assert info.prerequisites == "Grundlagen der Drachenkunde\nFeuerlöschen für Anfänger"


def test_prerequisites_match_any_label_containing_voraussetzung(html: str) -> None:
    changed = html.replace("<small>Voraussetzungen", "<small>Zugangsvoraussetzungen")
    assert parse_course_page(changed, PAGE_ID).prerequisites.startswith("Grundlagen")


def test_no_prerequisite_label_gives_none(html: str) -> None:
    changed = html.replace("<small>Voraussetzungen", "<small>Zulassung")
    assert parse_course_page(changed, PAGE_ID).prerequisites is None


def test_navigation_and_login_text_is_never_a_field(html: str) -> None:
    info = parse_course_page(html, PAGE_ID)
    labels = [label for label, _ in info.fields]
    texts = " ".join(label + " " + text for label, text in info.fields)
    for word in ("Login", "Anmelden", "Navigation", "Startseite"):
        assert word not in labels
        assert word not in texts


def test_to_json_shape(html: str) -> None:
    data = parse_course_page(html, PAGE_ID).to_json()
    assert set(data) == {"title", "code", "fields", "prerequisites"}
    assert data["code"] == "DRK101"
    assert data["fields"][0] == {"label": "Umfang", "text": "3,0 ECTS"}
    assert data["prerequisites"].startswith("Grundlagen der Drachenkunde")


def test_page_without_course_heading_is_source_changed() -> None:
    html = (FIXTURES / "course_without_heading.html").read_text(encoding="utf-8")
    with pytest.raises(SourceChanged, match="no course heading"):
        parse_course_page(html, 1)


def test_page_without_details_text_is_source_changed(html: str) -> None:
    changed = html.replace("Detailinformationen", "Details")
    with pytest.raises(SourceChanged, match="no course heading or details"):
        parse_course_page(changed, PAGE_ID)

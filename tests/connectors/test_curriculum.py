"""Curriculum page parser. The fixture is made up; only its HTML structure is that of the source."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from backend.connectors.base import SourceChanged
from backend.connectors.curriculum.parse import (
    Curriculum,
    CurriculumCourse,
    CurriculumGroup,
    parse_curriculum,
    version_page_id,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "curriculum" / "overview.html"
HTML = FIXTURE.read_text(encoding="utf-8")
FIRST_ROW, LAST_ROW = '<tr><td class="lightcell"> <b><a class="currlist"', "\n</table>      \t"
SELECTED = '<option value="9002_2030W" class="dropdownentry" selected>2030W</option>'


def changed(*replacements: tuple[str, str]) -> str:
    """The fixture with something replaced. Fails if there is nothing to replace."""
    html = HTML
    for old, new in replacements:
        assert old in html, old
        html = html.replace(old, new)
    return html


def row(name: str, ects: str, *, level: int = 0, group: bool = False) -> str:
    link = f'<a class="currlist" href="https://studienhandbuch.jku.at/900001">{name}</a>'
    link = f"<b>{link}</b>" if group else link
    return (
        f'<tr><td class="lightcell">{"." * 8 * level} {link}</td>'
        f'<td align="right" class="lightcell"><b>{ects}</b></td></tr>'
    )


MODULE = row("Grundlagen", "9,00", group=True)


def page(*rows: str) -> str:
    """The fixture with other rows in its overview."""
    start, end = HTML.index(FIRST_ROW), HTML.index(LAST_ROW)
    return HTML[:start] + "\n".join(rows) + HTML[end:]


def only_course(*rows: str) -> CurriculumCourse:
    (module,) = parse_curriculum(page(MODULE, *rows)).modules
    (course,) = module.courses()
    return course


def course(
    kind: str, title: str, ects: float, page_id: int, *, starred: bool = False
) -> CurriculumCourse:
    return CurriculumCourse(kind, title, ects, page_id, starred)


# --- the whole fixture -----------------------------------------------------------------------


def test_fixture_is_parsed_completely() -> None:
    assert parse_curriculum(HTML) == Curriculum(
        programme="Bachelorstudium Drachenkunde",
        code="UX 999/001",
        term="2030W",
        page_id=9002,
        star_note="Leider ist diese Information in Elbisch nicht verfügbar.",
        modules=(
            CurriculumGroup(
                "Grundlagen",
                9.0,
                9.0,
                900001,
                children=(
                    course("UE", "Drachenkunde 1", 1.5, 900002),
                    course("VL", "Drachenkunde 1", 3.0, 900003),
                    course("PR", "Feuerlöschen für Anfänger", 4.5, 900004),
                ),
            ),
            CurriculumGroup(
                "Begleitende Inhalte",
                6.0,
                6.0,
                900005,
                children=(
                    CurriculumGroup(
                        "Höflichkeit",
                        3.0,
                        3.0,
                        900006,
                        children=(
                            course("KV", "Tischmanieren", 3.0, 900007),
                            course("KS", "Verbeugen über Tage", 3.0, 900008),
                        ),
                    ),
                    # one level up again: belongs to the module, not to the group above it
                    course("KV", "VLSI für Zwerge", 3.0, 900009),
                ),
            ),
            CurriculumGroup(
                "Vertiefung",
                13.5,
                13.5,
                900010,
                children=(
                    CurriculumGroup(
                        "Allgemeine Vertiefung",
                        0.0,
                        13.5,
                        900011,
                        children=(
                            course("VL", "Cave Geometry", 3.0, 900012, starred=True),
                            course("KV", "Special Topics (1,5 ECTS)", 1.5, 900013, starred=True),
                            course("KV", "Special Topics (3 ECTS)", 3.0, 900014, starred=True),
                            course("KV", "Special Topics (4,5 ECTS)", 4.5, 900015, starred=True),
                            course("PR", "Praktikum: Höhlenbau", 6.0, 900016),
                        ),
                    ),
                    CurriculumGroup(
                        "Seminare",
                        0.0,
                        13.5,
                        900017,
                        children=(course("SE", "Seminar in Riddles", 3.0, 900018, starred=True),),
                    ),
                ),
            ),
            CurriculumGroup("Freie Flüge", 9.0, 9.0, 900019),
        ),
    )


def test_courses_of_a_module_are_flattened_in_page_order() -> None:
    modules = parse_curriculum(HTML).modules
    assert [[c.page_id for c in module.courses()] for module in modules] == [
        [900002, 900003, 900004],
        [900007, 900008, 900009],
        [900012, 900013, 900014, 900015, 900016, 900018],
        [],
    ]


def test_total_is_the_sum_of_the_modules_not_of_the_courses() -> None:
    assert parse_curriculum(HTML).ects_total == 37.5


def test_total_is_unknown_if_a_module_has_a_range() -> None:
    html = page(MODULE, row("Nebenfach", "12,00-24,00", group=True))
    assert parse_curriculum(html).ects_total is None


def test_total_is_not_a_float_sum() -> None:
    rows = [row(f"Modul {i}", "0,10", group=True) for i in range(3)]
    assert parse_curriculum(page(*rows)).ects_total == 0.3  # 0.1 + 0.1 + 0.1 != 0.3


# --- rows --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3,00", (3.0, 3.0)),
        ("36,00", (36.0, 36.0)),
        ("7,5", (7.5, 7.5)),
        ("3", (3.0, 3.0)),
        (" 3,00 ", (3.0, 3.0)),
        ("0,00-13,50", (0.0, 13.5)),
        ("0,00/3,00-13,50", (0.0, 13.5)),
        ("3,00/6,00", (3.0, 6.0)),
    ],
)
def test_group_ects(text: str, expected: tuple[float, float]) -> None:
    (module,) = parse_curriculum(page(row("Grundlagen", text, group=True))).modules
    assert (module.ects_min, module.ects_max) == expected


@pytest.mark.parametrize(
    "text", ["", "-", "3.00", "3,00 ECTS", "drei", "-3,00", "3,00-", "13,50-0,00", "1.000,00", "3,"]
)
def test_unreadable_ects(text: str) -> None:
    with pytest.raises(SourceChanged, match=r"row 1 .*ECTS"):
        parse_curriculum(page(row("Grundlagen", text, group=True)))


def test_a_course_needs_fixed_ects() -> None:
    with pytest.raises(SourceChanged, match=r"row 2 .*fixed ECTS"):
        parse_curriculum(page(MODULE, row("VL Rätsel", "3,00-6,00", level=1)))


def test_four_levels() -> None:
    (module,) = parse_curriculum(
        page(
            MODULE,
            row("A", "6,00", level=1, group=True),
            row("B", "3,00", level=2, group=True),
            row("VL Tief", "3,00", level=3),
            row("VL Flach", "3,00", level=1),
        )
    ).modules
    group, flat = module.children
    assert isinstance(group, CurriculumGroup)
    (inner,) = group.children
    assert isinstance(inner, CurriculumGroup)
    assert [c.title for c in inner.courses()] == ["Tief"]
    assert isinstance(flat, CurriculumCourse)


def test_a_new_course_type_is_accepted() -> None:
    assert only_course(row("VU Neues", "3,00", level=1)).course_type == "VU"


def test_a_group_may_start_with_two_capitals() -> None:
    (module,) = parse_curriculum(page(row("IT und Recht", "3,00", group=True))).modules
    assert module.title == "IT und Recht"


def test_a_title_may_start_with_a_dot() -> None:
    assert only_course(row("KV .NET für Elfen", "3,00", level=1)).title == ".NET für Elfen"
    (module,) = parse_curriculum(page(row(".NET", "3,00", group=True))).modules
    assert module.title == ".NET"


def test_star_without_explanation_is_only_a_flag() -> None:
    html = page(MODULE, row("VL <sup><abbr>(*)</abbr></sup>Rätsel", "3,00", level=1))
    curriculum = parse_curriculum(html)
    assert curriculum.star_note is None
    assert [(c.title, c.starred) for c in curriculum.modules[0].courses()] == [("Rätsel", True)]


def test_contradicting_star_explanations_are_not_used() -> None:
    stars = [f"<sup><abbr title='{why}'>(*)</abbr></sup>" for why in ("eins", "zwei")]
    rows = [row(f"VL {star}Rätsel", "3,00", level=1) for star in stars]
    assert parse_curriculum(page(MODULE, *rows)).star_note is None


def test_a_group_can_be_starred() -> None:
    (module,) = parse_curriculum(page(row("<sup>(*)</sup>Magic", "3,00", group=True))).modules
    assert (module.title, module.starred) == ("Magic", True)


@pytest.mark.parametrize(
    "href", ["", "https://example.org/5", "https://studienhandbuch.jku.at/x", "//evil/5", "/5/6"]
)
def test_other_links_give_no_page_id(href: str) -> None:
    html = page(MODULE.replace("https://studienhandbuch.jku.at/900001", href))
    assert parse_curriculum(html).modules[0].page_id is None


def test_page_id_of_a_relative_link() -> None:
    html = page(MODULE.replace("https://studienhandbuch.jku.at/900001", "/5?lang=en"))
    assert parse_curriculum(html).modules[0].page_id == 5


# --- structure that must not be guessed --------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "no module"),
        ([row("VL Rätsel", "3,00")], "outside of any module"),
        ([row("VL Rätsel", "3,00", level=1)], "row 1 .*no parent"),
        ([row("A", "3,00", level=1, group=True)], "row 1 .*no parent"),
        ([MODULE, row("VL Rätsel", "3,00", level=2)], "row 2 .*no parent"),
        (
            [MODULE, row("VL Rätsel", "3,00", level=1), row("VL Kind", "3,00", level=2)],
            "row 3 .*no parent",  # a course has no children
        ),
        ([MODULE.replace("> <b>", ">.... <b>")], "indentation"),
        ([MODULE.replace("> <b>", ">............ <b>")], "indentation"),
        ([row("VL Rätsel", "3,00", group=True)], "marked as a group"),
        ([row("Grundlagen", "9,00")], "neither"),
        ([MODULE, row("Vl Rätsel", "3,00", level=1)], "neither"),
        ([MODULE, row("VL", "3,00", level=1)], "neither"),
        ([row("", "9,00", group=True)], "no name"),
        ([row("(*)", "9,00", group=True)], "no name"),
        ([MODULE.replace("> <b>", ">........<b>")], "no name"),  # dots without a space
        (["<tr><td>Grundlagen</td></tr>"], "two cells"),
        (['<tr><td colspan="2">Hinweis</td></tr>'], "two cells"),
        ([MODULE, MODULE.replace("</tr>", "<td>x</td></tr>")], "row 2 .*two cells"),
        ([MODULE, "<tr><th>Modul</th><th>CP</th></tr>"], "row 2 .*two cells"),
    ],
)
def test_unknown_rows(rows: list[str], message: str) -> None:
    with pytest.raises(SourceChanged, match=message):
        parse_curriculum(page(*rows))


@pytest.mark.parametrize(
    "html",
    [
        "",
        "<html><body><h3>Wartung</h3></body></html>",
        "not html at all",
        changed(("<h3>Bachelorstudium Drachenkunde (UX 999/001)", "<h3>")),
        changed(("<h3>", "<h4>"), ("</h3>", "</h4>")),
        changed(("</h3>", "</h3><h3>Noch ein Studium</h3>")),
        changed(("ECTS Credits", "Aufwand")),
        changed(("<th ", "<td "), ("</th>", "</td>")),
        changed(('scope="col">Übersicht', 'scope="col">ECTS Übersicht')),
        changed(("</th>\n\t\t\t\t\t\t\t\t\t                    </tr>", "</th><th>x</th></tr>")),
        changed(('name="id"', 'name="version"')),
        changed((" selected>", ">")),
        changed(('class="dropdownentry">2031W', "selected>2031W")),
        changed(("9002_2030W", "9002")),
        changed(("9001_2029S", "9001_2029X")),
    ],
)
def test_unknown_pages(html: str) -> None:
    with pytest.raises(SourceChanged, match="Curriculum page"):
        parse_curriculum(html)


def test_messages_never_quote_the_page() -> None:
    with pytest.raises(SourceChanged) as info:
        parse_curriculum(page(row("GEHEIM", "GEHEIM", group=True)))
    assert "GEHEIM" not in str(info.value)


# --- heading and versions ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("heading", "expected"),
    [
        ("Masterstudium Rätsel (K 066/001)", ("Masterstudium Rätsel", "K 066/001")),
        ("Rätsel (033/521)", ("Rätsel", "033/521")),
        ("Rätsel", ("Rätsel", None)),
        ("Rätsel (neu)", ("Rätsel (neu)", None)),
        ("Rätsel (neu) (K 033/521)", ("Rätsel (neu)", "K 033/521")),
    ],
)
def test_heading(heading: str, expected: tuple[str, str | None]) -> None:
    html = changed(("Bachelorstudium Drachenkunde (UX 999/001)", heading))
    curriculum = parse_curriculum(html)
    assert (curriculum.programme, curriculum.code) == expected


@pytest.mark.parametrize(
    ("term", "expected"),
    [("2031W", 9003), ("2030W", 9002), ("2029S", 9001), ("2029W", None), ("2030", None)],
)
def test_version_page_id(term: str, expected: int | None) -> None:
    assert version_page_id(HTML, term) == expected


def test_version_page_id_needs_the_selector() -> None:
    with pytest.raises(SourceChanged, match="selector is missing"):
        version_page_id("<html></html>", "2030W")


def test_ambiguous_version() -> None:
    html = changed(("9001_2029S", "9001_2031W"))
    assert version_page_id(html, "2030W") == 9002
    with pytest.raises(SourceChanged, match="more than once"):
        version_page_id(html, "2031W")


def test_the_shown_version_is_taken_from_the_selector() -> None:
    html = changed((SELECTED, SELECTED.replace(" selected", "")), ("2031W</option>", "x</option>"))
    html = html.replace('<option value="9001_2029S"', '<option selected value="9001_2029S"')
    curriculum = parse_curriculum(html)
    assert (curriculum.page_id, curriculum.term) == (9001, "2029S")


# --- JSON --------------------------------------------------------------------------------------


def test_json_round_trip() -> None:
    curriculum = parse_curriculum(HTML)
    assert Curriculum.from_json(json.loads(json.dumps(curriculum.to_json()))) == curriculum


def test_json_round_trip_of_missing_values() -> None:
    curriculum = Curriculum("X", None, "2030W", 1, (CurriculumGroup("M", 0.0, 3.0, None),))
    assert Curriculum.from_json(json.loads(json.dumps(curriculum.to_json()))) == curriculum


def test_json_accepts_whole_numbers() -> None:
    data = parse_curriculum(HTML).to_json()
    data["modules"][0]["ects_min"] = 9  # as a JSON store may write 9.0
    assert Curriculum.from_json(data) == parse_curriculum(HTML)


def _drop(key: str) -> Callable[[dict[str, Any]], Any]:
    return lambda data: data.pop(key)


@pytest.mark.parametrize(
    "damage",
    [
        _drop("programme"),
        _drop("modules"),
        lambda data: data.update(page_id="9002"),
        lambda data: data.update(page_id=True),
        lambda data: data.update(term=None),
        lambda data: data.update(modules="abc"),
        lambda data: data.update(modules=["abc"]),
        lambda data: data.update(modules=None),
        lambda data: data["modules"][0].update(ects_min="9"),
        lambda data: data["modules"][0].update(ects_max=None),
        lambda data: data["modules"][0].pop("children"),
        lambda data: data["modules"][0]["children"][0].pop("ects"),
        lambda data: data["modules"][0]["children"][0].update(starred=0),
    ],
)
def test_damaged_json(damage: Callable[[dict[str, Any]], Any]) -> None:
    data = copy.deepcopy(parse_curriculum(HTML).to_json())
    damage(data)
    with pytest.raises(ValueError, match="stored curriculum"):
        Curriculum.from_json(data)

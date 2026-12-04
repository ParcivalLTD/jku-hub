"""Average and curriculum progress. All grades, courses and curricula are made up."""

from __future__ import annotations

import json
import random
from dataclasses import asdict, replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from backend.connectors.base import CourseItem, GradeItem
from backend.connectors.curriculum.parse import (
    Curriculum,
    CurriculumCourse,
    CurriculumGroup,
    parse_curriculum,
)
from backend.core.models import Course, Grade
from backend.core.progress import (
    Average,
    CourseProgress,
    Matching,
    ModuleProgress,
    Progress,
    average,
    match,
    progress,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "curriculum" / "overview.html"
CURRICULUM = parse_curriculum(FIXTURE.read_text(encoding="utf-8"))


def grade(
    title: str = "Drachenkunde 1",
    course_type: str | None = "VL",
    ects: float = 3.0,
    value: float | None = 2,
    *,
    nr: str | None = "123.456",
    term: str | None = "2030W",
    on: date = date(2031, 1, 31),
    sid: str | None = None,
) -> GradeItem:
    positive = value is None or value < 5
    return GradeItem(
        source="myjku",
        source_id=sid or f"{course_type} {title} {on} {nr}",
        title=title,
        grade="x",
        grade_short=None,
        numeric=value is not None,
        positive=positive,
        gpa_relevant=value is not None,
        gpa_value=value,
        ects=ects,
        graded_on=on,
        course_type=course_type,
        lva_nr=nr,
        term=term,
    )


def current(
    name: str,
    course_type: str | None,
    ects: float | None = 3.0,
    *lva_nrs: str,
    term: str | None = "2031S",
) -> CourseItem:
    nrs = lva_nrs or ("700.001",)
    return CourseItem(
        source="myjku",
        source_id=nrs[0],
        name=name,
        course_type=course_type,
        ects=ects,
        term=term,
        lva_nrs=nrs,
    )


def courses_of(*entries: tuple[str, str, float], ects: float = 30.0) -> Curriculum:
    """A curriculum with one module."""
    children = tuple(CurriculumCourse(kind, title, size, None) for kind, title, size in entries)
    module = CurriculumGroup("Modul", ects, ects, None, children=children)
    return Curriculum("Test", None, "2030W", 1, (module,))


def positions(matching: Matching[GradeItem]) -> list[int]:
    return [m.position for m in matching.matches]


def module_of(result: Progress[GradeItem], name: str) -> ModuleProgress:
    (module,) = [m for m in result.modules if m.name == name]
    return module


def statuses(module: ModuleProgress) -> list[str]:
    return [course.status for course in module.courses]


# --- average -------------------------------------------------------------------------------------


def test_average_without_grades() -> None:
    assert average([]) == Average(None, 0.0, 0)


def test_average_is_weighted_by_ects() -> None:
    grades = [grade(value=1, ects=6.0), grade(value=4, ects=3.0)]
    assert average(grades) == Average(2.0, 9.0, 2)


def test_average_counts_negative_grades() -> None:
    assert average([grade(value=1), grade(value=5)]) == Average(3.0, 6.0, 2)


def test_average_accepts_an_iterator() -> None:
    assert average(iter([grade(value=3)])).value == 3.0


@pytest.mark.parametrize(
    "ignored",
    [
        replace(grade(value=5, ects=100.0), gpa_relevant=False),
        replace(grade(value=5, ects=100.0), numeric=False),
        replace(grade(value=5, ects=100.0), gpa_value=None),
        grade(value=None, ects=100.0),  # "passed"
    ],
)
def test_average_ignores(ignored: GradeItem) -> None:
    assert average([ignored]) == Average(None, 0.0, 0)
    assert average([ignored, grade(value=2)]) == Average(2.0, 3.0, 1)


def test_average_needs_ects() -> None:
    assert average([grade(ects=0.0), grade(ects=0.0)]) == Average(None, 0.0, 2)


def test_a_grade_without_ects_has_no_weight() -> None:
    assert average([grade(value=1, ects=3.0), grade(value=5, ects=0.0)]) == Average(1.0, 3.0, 2)


@pytest.mark.parametrize(
    ("grades", "expected"),
    [
        # 1.125 -> half up; the banker's rounding of round() gives 1.12
        ([(1, 7.0), (2, 1.0)], 1.13),
        ([(2, 7.0), (3, 1.0)], 2.13),
        # exactly 1.005 and 2.675, which are below that as binary floats
        ([(1, 199.0), (2, 1.0)], 1.01),
        ([(2, 13.0), (3, 27.0)], 2.68),
        # 1.33… and 1.66…
        ([(1, 2.0), (2, 1.0)], 1.33),
        ([(1, 1.0), (2, 2.0)], 1.67),
        # 1.4949… must not become 1.5 (two roundings)
        ([(1, 100.0), (2, 98.0)], 1.49),
    ],
)
def test_average_rounds_once_and_half_up(
    grades: list[tuple[float, float]], expected: float
) -> None:
    assert average([grade(value=v, ects=e) for v, e in grades]).value == expected


def test_average_does_not_round_in_between() -> None:
    # Two decimals per step would lose each of these.
    grades = [grade(value=1, ects=0.004)] * 10 + [grade(value=2, ects=0.001)] * 10
    assert average(grades) == Average(1.2, 0.05, 20)


def test_average_has_no_floating_point_error() -> None:
    result = average([grade(value=1, ects=0.1)] * 3)
    assert result.ects == 0.3  # 0.1 + 0.1 + 0.1 != 0.3
    assert average([grade(value=1.1, ects=1.1)] * 3) == Average(1.1, 3.3, 3)


def test_average_does_not_depend_on_the_order() -> None:
    grades = [grade(value=1 + i % 4, ects=0.1 + i / 10) for i in range(12)]
    expected = average(grades)
    for seed in range(5):
        random.Random(seed).shuffle(grades)
        assert average(grades) == expected


# --- matching: titles and types --------------------------------------------------------------


@pytest.mark.parametrize(
    ("in_grade", "in_curriculum"),
    [
        ("Drachenkunde 1", "Drachenkunde 1"),
        ("DRACHENKUNDE  1 ", "drachenkunde 1"),
        ("Höhlen und Flüge", "Hoehlen und Fluege"),
        ("ÄRGER MIT ÖLEN", "Aerger mit oelen"),
        ("Hoehlen", "Ho\u0308hlen"),  # decomposed umlaut
        ("Großes Maß", "GROSSES MASS"),
        ("Résumé lesen", "Resume lesen"),
        ("Human/Dragon Interaction", "Human-Dragon Interaction"),
        ("Praktikum: Höhlenbau", "Praktikum Höhlenbau"),
        ("Rätsel \u2013 Teil 2", "Rätsel - Teil 2"),
        ("Rätsel\u00a0und\tReime", "Rätsel und Reime"),
        ("Rät\u00adsel", "Rätsel"),  # soft hyphen
        ("Zoll² Ⅱ", "Zoll2 II"),
        ("Riddles", "(*)Riddles"),
        ("(*) Riddles", "Riddles"),
        ("Special Topics", "Special Topics (1,5 ECTS)"),
        ("Special Topics (3 ECTS)", "Special Topics (4.5 ects)"),
        ("Systems with C++", "systems with c++"),
    ],
)
def test_titles_that_are_the_same(in_grade: str, in_curriculum: str) -> None:
    for a, b in [(in_grade, in_curriculum), (in_curriculum, in_grade)]:
        assert positions(match([grade(a)], courses_of(("VL", b, 3.0)))) == [0]


@pytest.mark.parametrize(
    ("in_grade", "in_curriculum"),
    [
        ("Drachenkunde 1", "Drachenkunde 2"),
        ("Drachenkunde", "Drachenkunde 1"),
        ("Drachenkunde I", "Drachenkunde 1"),
        ("Drachenkund", "Drachenkunde"),
        ("Drachen Kunde", "Drachenkunde"),
        ("Einführung in Rätsel", "Rätsel"),
        ("Rätsel", "Riddles"),
        ("Rätsel und Reime", "Reime und Rätsel"),
        ("Systems with C", "Systems with C++"),
        ("Systems with C#", "Systems with C"),
        ("Hohlen", "Höhlen"),
        ("Rätsel (2 Teile)", "Rätsel"),
        ("", ""),
        ("(*)", "(3 ECTS)"),  # nothing left to compare
    ],
)
def test_titles_that_are_different(in_grade: str, in_curriculum: str) -> None:
    for a, b in [(in_grade, in_curriculum), (in_curriculum, in_grade)]:
        matching = match([grade(a)], courses_of(("VL", b, 3.0)))
        assert matching.matches == ()
        assert [g.title for g in matching.unmatched] == [a]


@pytest.mark.parametrize(
    ("in_grade", "in_curriculum"),
    [("VL", "VL"), ("VO", "VL"), ("VL", "VO"), ("VO", "VO"), ("ue", "UE"), (" KV ", "KV")],
)
def test_types_that_are_the_same(in_grade: str, in_curriculum: str) -> None:
    matching = match([grade("Rätsel", in_grade)], courses_of((in_curriculum, "Rätsel", 3.0)))
    assert positions(matching) == [0]


@pytest.mark.parametrize(
    ("in_grade", "in_curriculum"),
    [("UE", "VL"), ("VO", "UE"), ("KV", "VL"), ("SE", "PS"), ("V", "VL"), (None, "VL"), ("", "VL")],
)
def test_types_that_are_different(in_grade: str | None, in_curriculum: str) -> None:
    matching = match([grade("Rätsel", in_grade)], courses_of((in_curriculum, "Rätsel", 3.0)))
    assert matching.matches == ()
    assert len(matching.unmatched) == 1


def test_lecture_and_exercise_of_the_same_name() -> None:
    matching = match(
        [grade("Drachenkunde 1", "UE", 1.5), grade("Drachenkunde 1", "VO")], CURRICULUM
    )
    assert [(m.grade.course_type, m.course.course_type, m.module) for m in matching.matches] == [
        ("UE", "UE", "Grundlagen"),
        ("VO", "VL", "Grundlagen"),
    ]


# --- matching: one to one ------------------------------------------------------------------------


def test_no_grades() -> None:
    assert match([], CURRICULUM) == Matching((), ())


def test_negative_grades_are_neither_matched_nor_unmatched() -> None:
    assert match([grade(value=5)], CURRICULUM) == Matching((), ())


def test_a_negative_attempt_does_not_block_the_positive_one() -> None:
    failed = grade(value=5, on=date(2031, 3, 1))
    passed = grade(value=4, on=date(2031, 1, 31))
    matching = match([failed, passed], CURRICULUM)
    assert [m.grade for m in matching.matches] == [passed]
    assert matching.unmatched == ()


def test_non_numeric_positive_grades_match() -> None:
    assert positions(match([grade(value=None)], CURRICULUM)) == [1]


def test_without_curriculum_every_positive_grade_is_unmatched() -> None:
    good, bad = grade(), grade(value=5)
    assert match([good, bad], None) == Matching((), (good,))


def test_a_course_is_matched_once_and_the_newest_grade_gets_it() -> None:
    old = grade(on=date(2030, 2, 1), sid="1")
    new = grade(on=date(2031, 2, 1), sid="2")
    for grades in ([old, new], [new, old]):
        matching = match(grades, CURRICULUM)
        assert [m.grade for m in matching.matches] == [new]
        assert matching.unmatched == (old,)


def test_equal_ects_beat_the_newest_grade() -> None:
    fitting = grade(ects=3.0, on=date(2030, 2, 1), sid="fitting")
    newer = grade(ects=6.0, on=date(2031, 2, 1), sid="newer")
    matching = match([newer, fitting], courses_of(("VL", "Drachenkunde 1", 3.0)))
    assert [m.grade for m in matching.matches] == [fitting]


def test_a_grade_matches_one_course_only() -> None:
    curriculum = courses_of(("VL", "Rätsel", 3.0), ("VL", "Rätsel", 3.0), ("VO", "Rätsel", 3.0))
    matching = match([grade("Rätsel")], curriculum)
    assert positions(matching) == [0]  # curriculum order


def test_two_grades_take_two_equal_courses() -> None:
    curriculum = courses_of(("VL", "Rätsel", 3.0), ("VL", "Rätsel", 3.0))
    matching = match([grade("Rätsel", sid="a"), grade("Rätsel", sid="b")], curriculum)
    assert sorted(positions(matching)) == [0, 1]


@pytest.mark.parametrize(("ects", "position"), [(1.5, 7), (3.0, 8), (4.5, 9)])
def test_equal_ects_are_preferred(ects: float, position: int) -> None:
    assert positions(match([grade("Special Topics", "KV", ects)], CURRICULUM)) == [position]


def test_curriculum_order_if_no_ects_are_equal() -> None:
    assert positions(match([grade("Special Topics", "KV", 6.0)], CURRICULUM)) == [7]


def test_different_ects_still_match() -> None:
    assert positions(match([grade(ects=2.0)], CURRICULUM)) == [1]


def test_equal_ects_are_assigned_first_for_all_grades() -> None:
    # The newer grade has no equal course. It must leave 1.5 to the older one.
    grades = [
        grade("Special Topics", "KV", 6.0, on=date(2031, 2, 1), sid="other"),
        grade("Special Topics", "KV", 1.5, on=date(2030, 2, 1), sid="exact"),
    ]
    matching = match(grades, CURRICULUM)
    assert {m.grade.source_id: m.course.ects for m in matching.matches} == {
        "exact": 1.5,
        "other": 3.0,
    }


def test_more_grades_than_courses() -> None:
    grades = [grade("Special Topics", "KV", 3.0, sid=str(i)) for i in range(5)]
    matching = match(grades, CURRICULUM)
    assert len(matching.matches) == 3
    assert len(matching.unmatched) == 2


def test_the_result_does_not_depend_on_the_order() -> None:
    grades = [
        grade("Special Topics", "KV", ects, on=date(2031, month, 1), sid=f"{ects}-{month}")
        for ects in (1.5, 3.0, 6.0)
        for month in (1, 2)
    ]
    grades += [replace(g, source_id=g.source_id + "b") for g in grades]  # same day
    expected = {m.grade.source_id: m.position for m in match(grades, CURRICULUM).matches}
    assert len(expected) == 3
    for seed in range(10):
        random.Random(seed).shuffle(grades)
        found = {m.grade.source_id: m.position for m in match(grades, CURRICULUM).matches}
        assert found == expected


def test_matches_and_unmatched_keep_the_order_of_the_input() -> None:
    grades = [
        grade("Unbekannt B", on=date(2030, 1, 1)),
        grade("Cave Geometry", on=date(2030, 1, 1)),
        grade("Unbekannt A", on=date(2031, 1, 1)),
        grade("Drachenkunde 1", on=date(2031, 1, 1)),
    ]
    matching = match(grades, CURRICULUM)
    assert [m.grade.title for m in matching.matches] == ["Cave Geometry", "Drachenkunde 1"]
    assert [g.title for g in matching.unmatched] == ["Unbekannt B", "Unbekannt A"]


def test_module_of() -> None:
    known, unknown = grade("Tischmanieren", "KV"), grade("Unbekannt")
    matching = match([known, unknown], CURRICULUM)
    assert matching.module_of(known) == "Begleitende Inhalte"  # the module, not the group
    assert matching.module_of(unknown) is None
    assert matching.module_of(replace(known, source="other")) is None


# --- progress ------------------------------------------------------------------------------------


def test_empty_input() -> None:
    assert progress([], [], None) == Progress(None, None, None, 0.0, (), ())


def test_without_curriculum() -> None:
    good, bad = grade(ects=4.5), grade("Rätsel", value=5)
    result = progress([good, bad], [current("Rätsel", "VL")], None)
    assert result == Progress(None, None, None, 4.5, (good,), ())


def test_nothing_done_yet() -> None:
    result = progress([], [], CURRICULUM)
    assert (result.programme, result.version) == ("Bachelorstudium Drachenkunde", "2030W")
    assert (result.ects_total, result.ects_done, result.unmatched) == (37.5, 0.0, ())
    assert [(m.name, m.ects_required, m.ects_done) for m in result.modules] == [
        ("Grundlagen", 9.0, 0.0),
        ("Begleitende Inhalte", 6.0, 0.0),
        ("Vertiefung", 13.5, 0.0),
        ("Freie Flüge", 9.0, 0.0),
    ]
    assert {status for m in result.modules for status in statuses(m)} == {"open"}


def test_a_module_in_progress() -> None:
    result = progress(
        [grade("Drachenkunde 1", "VO", 3.0, nr="123.456", term="2030W")],
        [current("Drachenkunde 1", "UE", 1.5, "123.457")],
        CURRICULUM,
    )
    assert module_of(result, "Grundlagen") == ModuleProgress(
        name="Grundlagen",
        ects_required=9.0,
        ects_done=3.0,
        courses=(
            CourseProgress("Drachenkunde 1", "UE", 1.5, "current", "2031S-123.457"),
            CourseProgress("Drachenkunde 1", "VL", 3.0, "done", "2030W-123.456"),
            CourseProgress("Feuerlöschen für Anfänger", "PR", 4.5, "open", None),
        ),
    )


def test_status_is_assigned_to_the_right_module() -> None:
    result = progress(
        [grade("Seminar in Riddles", "SE"), grade("VLSI für Zwerge", "KV")],
        [current("Cave Geometry", "VO")],
        CURRICULUM,
    )
    assert [statuses(m) for m in result.modules] == [
        ["open", "open", "open"],
        ["open", "open", "done"],
        ["current", "open", "open", "open", "open", "done"],
        [],
    ]
    assert [m.ects_done for m in result.modules] == [0.0, 3.0, 3.0, 0.0]


def test_negative_grades_do_not_count() -> None:
    result = progress([grade(value=5)], [], CURRICULUM)
    assert (result.ects_done, result.unmatched) == (0.0, ())
    assert statuses(module_of(result, "Grundlagen")) == ["open", "open", "open"]


def test_non_numeric_positive_grades_count() -> None:
    result = progress([grade(value=None)], [], CURRICULUM)
    assert result.ects_done == module_of(result, "Grundlagen").ects_done == 3.0


def test_recognised_grades_count() -> None:
    recognised = replace(grade(nr=None, term=None, value=None), recognised=True)
    foreign = replace(grade("Auslandskurs", None, 4.0, nr=None, term=None), recognised=True)
    result = progress([recognised, foreign], [], CURRICULUM)
    assert result.ects_done == 7.0
    assert result.unmatched == (foreign,)
    done = module_of(result, "Grundlagen").courses[1]
    assert (done.status, done.course_key) == ("done", None)


def test_unmatched_grades_count_overall_but_in_no_module() -> None:
    result = progress([grade("Kochen", "KV", 6.0)], [], CURRICULUM)
    assert result.ects_done == 6.0
    assert [m.ects_done for m in result.modules] == [0.0, 0.0, 0.0, 0.0]


def test_overall_sum_is_plain_and_the_module_is_capped() -> None:
    curriculum = courses_of(("VL", "A", 3.0), ("VL", "B", 3.0), ("VL", "C", 3.0), ects=6.0)
    result = progress([grade(t) for t in "ABC"], [], curriculum)
    assert result.ects_done == 9.0
    assert module_of(result, "Modul").ects_done == 6.0
    assert statuses(module_of(result, "Modul")) == ["done"] * 3


def test_a_duplicate_counts_overall_but_once_in_the_module() -> None:
    grades = [grade(sid="a"), grade(sid="b")]
    result = progress(grades, [], CURRICULUM)
    assert result.ects_done == 6.0
    assert module_of(result, "Grundlagen").ects_done == 3.0
    assert [g.source_id for g in result.unmatched] == ["b"]


def test_ects_done_are_those_of_the_grade() -> None:
    module = module_of(progress([grade(ects=2.0)], [], CURRICULUM), "Grundlagen")
    assert module.ects_done == 2.0
    assert module.courses[1].ects == 3.0


def test_open_electives_are_not_missing() -> None:
    electives = [
        grade("Cave Geometry", "VL", 3.0),
        grade("Praktikum: Höhlenbau", "PR", 6.0),
        grade("Special Topics", "KV", 4.5),
    ]
    result = progress(electives, [], CURRICULUM)
    module = module_of(result, "Vertiefung")
    assert module.ects_required == module.ects_done == 13.5
    assert sum(c.ects for c in module.courses) > module.ects_required
    assert statuses(module).count("open") == 3  # still offered
    assert result.ects_total == 37.5


def test_the_second_course_of_a_choice_does_not_replace_another_course() -> None:
    both = [grade("Tischmanieren", "KV"), grade("Verbeugen über Tage", "KS")]
    result = progress(both, [], CURRICULUM)
    module = module_of(result, "Begleitende Inhalte")
    assert statuses(module) == ["done", "done", "open"]
    assert module.ects_done == 3.0  # of 6: "VLSI für Zwerge" is still missing
    assert result.ects_done == 6.0
    complete = progress([*both, grade("VLSI für Zwerge", "KV")], [], CURRICULUM)
    assert module_of(complete, "Begleitende Inhalte").ects_done == 6.0


def test_a_module_with_a_range_requires_its_smaller_figure() -> None:
    course = CurriculumCourse("VL", "A", 6.0, None)
    module = CurriculumGroup("Nebenfach", 3.0, 9.0, None, children=(course,))
    result = progress([grade("A", ects=6.0)], [], Curriculum("T", None, "2030W", 1, (module,)))
    assert result.ects_total is None
    assert (result.modules[0].ects_required, result.modules[0].ects_done) == (3.0, 3.0)


def test_sums_have_no_floating_point_error() -> None:
    curriculum = courses_of(*[("VL", t, 0.1) for t in "ABC"], ects=1.0)
    result = progress([grade(t, ects=0.1) for t in "ABC"], [], curriculum)
    assert result.ects_done == 0.3  # 0.1 + 0.1 + 0.1 != 0.3
    assert result.modules[0].ects_done == 0.3


def test_a_complete_module_is_exactly_complete() -> None:
    curriculum = courses_of(*[("VL", t, 0.1) for t in "ABCDEFGHIJ"], ects=1.0)
    result = progress([grade(t, ects=0.1) for t in "ABCDEFGHIJ"], [], curriculum)
    assert result.modules[0].ects_done == result.modules[0].ects_required


# --- current courses -----------------------------------------------------------------------------


def test_a_done_course_stays_done_when_taken_again() -> None:
    result = progress([grade()], [current("Drachenkunde 1", "VL")], CURRICULUM)
    assert statuses(module_of(result, "Grundlagen")) == ["open", "done", "open"]


def test_a_failed_course_can_be_current() -> None:
    result = progress([grade(value=5)], [current("Drachenkunde 1", "VL")], CURRICULUM)
    assert statuses(module_of(result, "Grundlagen")) == ["open", "current", "open"]


def test_a_current_course_fills_one_entry() -> None:
    result = progress([], [current("Special Topics", "KV", 3.0)], CURRICULUM)
    assert statuses(module_of(result, "Vertiefung"))[1:4] == ["open", "current", "open"]


def test_a_current_course_without_ects() -> None:
    result = progress([], [current("Special Topics", "KV", None)], CURRICULUM)
    assert statuses(module_of(result, "Vertiefung"))[1:4] == ["current", "open", "open"]


def test_a_graded_course_still_listed_as_current_takes_no_second_entry() -> None:
    graded = grade("Special Topics", "KV", 3.0, nr="700.001", term="2031S")
    listed = current("Special Topics", "KV", 3.0, "700.001", term="2031S")
    result = progress([graded], [listed], CURRICULUM)
    assert statuses(module_of(result, "Vertiefung"))[1:4] == ["open", "done", "open"]


def test_another_course_of_the_same_name_is_current() -> None:
    graded = grade("Special Topics", "KV", 3.0, nr="700.001", term="2031S")
    other = current("Special Topics", "KV", 1.5, "700.002", term="2031S")
    result = progress([graded], [other], CURRICULUM)
    assert statuses(module_of(result, "Vertiefung"))[1:4] == ["current", "done", "open"]


def test_another_course_of_the_same_name_and_size_takes_the_next_entry() -> None:
    graded = grade("Special Topics", "KV", 3.0, nr="700.001", term="2030W")
    other = current("Special Topics", "KV", 3.0, "700.001", term="2031S")
    result = progress([graded], [other], CURRICULUM)
    assert statuses(module_of(result, "Vertiefung"))[1:4] == ["current", "done", "open"]


def test_a_course_listed_twice_is_one_course() -> None:
    twice = [current("Special Topics", "KV", 3.0, "700.001") for _ in range(2)]
    result = progress([], twice, CURRICULUM)
    assert statuses(module_of(result, "Vertiefung"))[1:4] == ["open", "current", "open"]


def test_courses_without_an_lva_number_are_not_taken_for_the_same_course() -> None:
    items = [
        replace(current(title, kind, 3.0), lva_nrs=())
        for title, kind in [("Tischmanieren", "KV"), ("Cave Geometry", "VL")]
    ]
    result = progress([grade(nr=None, term=None)], items, CURRICULUM)
    assert [c.course_key for m in result.modules for c in m.courses if c.status == "current"] == [
        None,
        None,
    ]


def test_courses_without_a_type_are_ignored() -> None:
    # Moodle lists the same course without a type. It must not hide the myJKU one either.
    moodle = current("VL Drachenkunde 1", None, None, "123.456")
    result = progress([], [moodle, current("Drachenkunde 1", "VL", 3.0, "123.456")], CURRICULUM)
    assert statuses(module_of(result, "Grundlagen")) == ["open", "current", "open"]


def test_unknown_current_courses_change_nothing() -> None:
    assert progress([], [current("Kochen", "KV")], CURRICULUM) == progress([], [], CURRICULUM)


def test_current_courses_add_no_ects() -> None:
    result = progress([], [current("Drachenkunde 1", "VL")], CURRICULUM)
    assert (result.ects_done, module_of(result, "Grundlagen").ects_done) == (0.0, 0.0)


# --- use by the API --------------------------------------------------------------------------


def test_modules_are_json_in_the_shape_of_the_api() -> None:
    (module, *_) = progress([grade()], [], CURRICULUM).modules
    data = json.loads(json.dumps(asdict(module)))
    assert set(data) == {"name", "ects_required", "ects_done", "courses"}
    assert data["courses"][1] == {
        "title": "Drachenkunde 1",
        "course_type": "VL",
        "ects": 3.0,
        "status": "done",
        "course_key": "2030W-123.456",
    }


def test_database_rows_work_like_items() -> None:
    now = datetime(2031, 2, 1, tzinfo=UTC)
    item = grade()
    values = asdict(item)
    rows = [Grade(id=1, first_seen_at=now, updated_at=now, content_hash="h", **values)]
    taken = Course(
        source="myjku",
        source_id="c",
        first_seen_at=now,
        updated_at=now,
        content_hash="h",
        name="Drachenkunde 1",
        course_type="UE",
        ects=1.5,
        term="2031S",
        lva_nrs=["700.001"],
    )
    result = progress(rows, [taken], CURRICULUM)
    assert average(rows) == average([item])
    assert statuses(result.modules[0]) == ["current", "done", "open"]
    assert match(rows, CURRICULUM).module_of(rows[0]) == "Grundlagen"


def test_the_input_is_not_changed() -> None:
    grades = [grade("Cave Geometry"), grade()]
    taken = [current("Tischmanieren", "KV")]
    before = (list(grades), list(taken))
    progress(grades, taken, CURRICULUM)
    assert (grades, taken) == before


def test_iterators_are_accepted() -> None:
    result = progress(iter([grade()]), iter([current("Cave Geometry", "VL")]), CURRICULUM)
    assert result.ects_done == 3.0
    assert statuses(module_of(result, "Vertiefung"))[0] == "current"

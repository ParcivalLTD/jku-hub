"""myJKU parsers. All fixtures are made up; see tests/fixtures/myjku."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from backend.connectors.base import CourseItem, ExamItem, GradeItem, SourceChanged
from backend.connectors.myjku import parse

FIXTURES = Path(__file__).parents[1] / "fixtures" / "myjku"
MARKER = "Geheim-99"  # planted in fields that must not be used or quoted

Step = str | int
Path_ = tuple[Step, ...]


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def parse_assignments(data: object) -> list[CourseItem]:
    return parse.parse_assignments(data, "2030W")


Parser = Callable[[object], Any]
PARSERS: dict[str, Parser] = {
    "certificates.json": parse.parse_certificates,
    "assignments.json": parse_assignments,
    "exams.json": parse.parse_exams,
    "term_info.json": parse.parse_term_info,
    "studies.json": parse.parse_studies,
    "steop.json": parse.parse_steop,
    "available_terms.json": parse.parse_terms,
}


def at(data: Any, path: Path_) -> Any:
    for step in path:
        data = data[step]
    return data


def changed(fixture: str, path: Path_, value: object) -> Any:
    data = load(fixture)
    at(data, path[:-1])[path[-1]] = value
    return data


# --- strictness ----------------------------------------------------------------------------

CERT: Path_ = ("certificates", "2031S", 1)
COURSE: Path_ = (1, "studentAssignmentCourse", "course")
PERIOD: Path_ = (1, "examRegistrationPeriod")
OPTION: Path_ = (1, "studyPartOptions", 1)
GROUP: Path_ = ("steops", 0, "steopGroups", 1)

# Null, a wrong type and a missing key are all refused.
REQUIRED: dict[str, list[Path_]] = {
    "certificates.json": [
        ("certificates",),
        (*CERT, "uniqueId"),
        (*CERT, "type"),
        (*CERT, "examDate"),
        (*CERT, "ects"),
        (*CERT, "grade"),
        (*CERT, "grade", "description"),
        (*CERT, "grade", "positive"),
        (*CERT, "grade", "numeric"),
        (*CERT, "grade", "gpaRelevant"),
        (*CERT, "grade", "gpaValue"),  # this grade is numeric and GPA-relevant
        (*CERT, "course"),
        (*CERT, "course", "courseNr"),
        (*CERT, "course", "courseClass"),
        (*CERT, "course", "courseClassVariant"),
        (*CERT, "course", "courseClassVariant", "title"),
    ],
    "assignments.json": [
        (1, "studentAssignmentCourse"),
        COURSE,
        (*COURSE, "courseNr"),
        (*COURSE, "termId"),
        (*COURSE, "courseClass"),
        (*COURSE, "courseClassVariant"),
        (*COURSE, "courseClassVariant", "title"),
        (*COURSE, "headTeachers"),
    ],
    "exams.json": [
        (1, "examId"),
        (1, "courseClassVariantTitle"),
        (1, "courseNr"),
        (1, "termId"),
        (1, "examDateBegin"),
        (1, "pastExamIndicator"),
        PERIOD,
    ],
    "term_info.json": [
        ("assignmentCount",),
        ("ectsSum",),
        ("termId",),
        ("termBegin",),
        ("termEnd",),
        ("termCoursesBegin",),
        ("termCoursesEnd",),
    ],
    "studies.json": [
        (1, "studyDesc"),
        (1, "studyDesc", "inscriptionState"),
        (1, "studyDesc", "steopCompleted"),
        (1, "studyPartOptions"),
        (0, "studyPartOptions"),  # also checked in studies that are not chosen
        (0, "studyPartOptions", 0, "isPreferredStudyPartOption"),
        (*OPTION, "isPreferredStudyPartOption"),
        (*OPTION, "curriculumId"),
        (*OPTION, "studyPartDesc"),
        (*OPTION, "studyPartDesc", "studyPartCode"),
        (*OPTION, "studyPartDesc", "studyPartTerm"),
        (*OPTION, "studyPartDesc", "studyPartTitle"),
    ],
    "steop.json": [("steopState",), ("steops",), ("steops", 0, "steopGroups")],
    "available_terms.json": [
        (1, "termId"),
        (1, "mainRegistrationPeriod", "startDate"),
        (1, "mainRegistrationPeriod", "endDate"),
    ],
}
# The key must be there and have the right type, but null means "unknown".
NULLABLE: dict[str, list[Path_]] = {
    "certificates.json": [
        (*CERT, "grade", "shortForm"),
        (*CERT, "course", "courseClass", "courseClassType"),
    ],
    "assignments.json": [
        (1, "moodleUrl"),
        (*COURSE, "courseClass", "courseClassType"),
        (*COURSE, "courseClass", "ects"),
        (*COURSE, "courseClass", "hoursPerWeek"),
        (*COURSE, "courseClassVariant", "shortForm"),
        (*COURSE, "headTeachers", 0, "firstName"),
        (*COURSE, "headTeachers", 0, "lastName"),
    ],
    "exams.json": [
        (1, "examDateEnd"),
        (1, "courseType"),
        (1, "location"),
        (1, "examMode"),
        (1, "examRegistrationState"),
        (*PERIOD, "activeRegsCount"),
        (*PERIOD, "examRegistrationBegin"),
        (*PERIOD, "examRegistrationEnd"),
        (*PERIOD, "examUnregistrationDeadline"),
        (*PERIOD, "maxRegistrations"),
    ],
    "studies.json": [(1, "studyDesc", "studyEnd")],
    "steop.json": [(*GROUP, "requiredEcts"), (*GROUP, "completedEcts")],
}


def cases(table: dict[str, list[Path_]]) -> list[tuple[str, Path_]]:
    return [(fixture, path) for fixture, paths in table.items() for path in paths]


@pytest.mark.parametrize(("fixture", "path"), cases(REQUIRED) + cases(NULLABLE))
def test_used_fields_must_be_there(fixture: str, path: Path_) -> None:
    data = load(fixture)
    PARSERS[fixture](data)  # the untouched fixture parses
    del at(data, path[:-1])[path[-1]]
    with pytest.raises(SourceChanged, match=rf"\.{path[-1]} is missing"):
        PARSERS[fixture](data)


@pytest.mark.parametrize(("fixture", "path"), cases(REQUIRED))
def test_required_fields_may_not_be_null(fixture: str, path: Path_) -> None:
    with pytest.raises(SourceChanged, match=rf"{path[-1]}\b"):
        PARSERS[fixture](changed(fixture, path, None))


@pytest.mark.parametrize(("fixture", "path"), cases(NULLABLE))
def test_nullable_fields(fixture: str, path: Path_) -> None:
    PARSERS[fixture](changed(fixture, path, None))


@pytest.mark.parametrize(("fixture", "path"), cases(REQUIRED) + cases(NULLABLE))
def test_wrong_types_name_the_field_but_not_the_value(fixture: str, path: Path_) -> None:
    original = at(load(fixture), path)
    wrong: list[object] = [[MARKER]] if not isinstance(original, list) else [{MARKER: 1}]
    if not isinstance(original, str) and original is not None:
        wrong.append(MARKER)
    for value in wrong:
        with pytest.raises(SourceChanged, match=rf"{path[-1]}\b") as info:
            PARSERS[fixture](changed(fixture, path, value))
        assert MARKER not in str(info.value)
        assert info.value.__cause__ is info.value.__context__ is None


def test_every_bad_row_raises() -> None:
    """Whatever the position of the row, and whatever replaces it."""
    lists: list[tuple[str, Path_]] = [
        ("certificates.json", ("certificates", "2031S")),
        ("certificates.json", ("certificates", "2030W")),
        ("assignments.json", ()),
        ("exams.json", ()),
        ("studies.json", ()),
        ("studies.json", (1, "studyPartOptions")),
        ("steop.json", ("steops",)),
        ("steop.json", ("steops", 0, "steopGroups")),
        ("available_terms.json", ()),
        ("assignments.json", (0, "studentAssignmentCourse", "course", "headTeachers")),
    ]
    for fixture, path in lists:
        for i in range(len(at(load(fixture), path))):
            for bad in (None, {}, [], MARKER, 7):
                with pytest.raises(SourceChanged) as info:
                    PARSERS[fixture](changed(fixture, (*path, i), bad))
                assert f"[{i}]" in str(info.value)
                assert MARKER not in str(info.value)


@pytest.mark.parametrize("fixture", sorted(PARSERS))
@pytest.mark.parametrize("data", [None, "x", 1, True, "wrong container"])
def test_wrong_top_level(fixture: str, data: object) -> None:
    if data == "wrong container":
        data = {} if isinstance(load(fixture), list) else []
    with pytest.raises(SourceChanged, match=r"is not (an object|a list)"):
        PARSERS[fixture](data)


def objects(data: Any) -> Iterator[dict[str, Any]]:
    if isinstance(data, dict):
        yield data
    for child in data.values() if isinstance(data, dict) else data:
        if isinstance(child, dict | list):
            yield from objects(child)


@pytest.mark.parametrize("fixture", sorted(PARSERS))
def test_extra_fields_are_ignored(fixture: str) -> None:
    data = load(fixture)
    expected = PARSERS[fixture](data)
    for obj in list(objects(data)):
        if set(obj) != {"2031S", "2030W"}:  # the group of certificates: keys are terms
            obj["brandNew"] = {MARKER: [1]}
    assert PARSERS[fixture](data) == expected


# Every field a parser may read; all others are filled with the marker.
ALLOWED = {step for table in (REQUIRED, NULLABLE) for _, path in cases(table) for step in path}
ALLOWED |= {"termId"}


def test_nothing_else_is_stored() -> None:
    for fixture, parser in PARSERS.items():
        data = load(fixture)
        for obj in list(objects(data)):
            for key in obj:
                if key not in ALLOWED and not key.endswith("Period") and key[:2] != "20":
                    obj[key] = MARKER
        assert MARKER not in repr(parser(data))


# --- grades --------------------------------------------------------------------------------


def test_parse_certificates() -> None:
    good, fail, passed, recognised = parse.parse_certificates(load("certificates.json"))
    assert good == GradeItem(
        source="myjku",
        source_id="cert-0001",
        title="Erfundene Algebra",
        grade="gut",
        grade_short="2",
        numeric=True,
        positive=True,
        gpa_relevant=True,
        gpa_value=2.0,
        ects=3.0,  # of the certificate, not of the course class
        graded_on=date(2031, 7, 1),
        course_type="VL",
        lva_nr="123.456",
        term="2031S",
    )
    assert type(good.gpa_value) is float
    assert type(good.graded_on) is date

    assert (fail.grade, fail.positive, fail.gpa_value) == ("nicht genügend", False, 5.0)
    assert (fail.ects, fail.lva_nr) == (1.5, "123.45A")

    assert (passed.grade, passed.grade_short) == ("mit Erfolg teilgenommen", "T")
    assert (passed.numeric, passed.gpa_relevant, passed.positive) == (False, False, True)
    assert passed.gpa_value is None  # although the response has a 0
    assert type(passed.ects) is float

    assert recognised.recognised
    assert recognised.lva_nr is None
    assert recognised.term == "2030W"  # from the group, its course has no term
    assert (recognised.numeric, recognised.gpa_relevant) == (True, False)
    assert (recognised.grade, recognised.gpa_value) == ("sehr gut", None)  # not derived from it
    assert [g.recognised for g in (good, fail, passed)] == [False] * 3


def test_certificates_are_empty() -> None:
    assert parse.parse_certificates({"certificates": {}}) == []
    assert parse.parse_certificates({"certificates": {"2030W": []}}) == []


def test_course_term_beats_group_key() -> None:
    data = changed("certificates.json", (*CERT, "course", "termId"), "2029W")
    assert [g.term for g in parse.parse_certificates(data)] == ["2031S", "2029W", "2030W", "2030W"]


@pytest.mark.parametrize("missing", [None, "", "delete"])
def test_group_key_is_the_fallback_term(missing: str | None) -> None:
    data = changed("certificates.json", (*CERT, "course", "termId"), missing)
    if missing == "delete":
        del at(data, CERT)["course"]["termId"]
    assert parse.parse_certificates(data)[1].term == "2031S"


def test_unusable_terms() -> None:
    rows = load("certificates.json")["certificates"]["2030W"]
    data = {"certificates": {MARKER: rows}}
    with pytest.raises(SourceChanged, match="group key") as info:
        parse.parse_certificates(data)
    assert MARKER not in str(info.value)
    assert parse.parse_certificates({"certificates": {MARKER: rows[:1]}})[0].term == "2030W"
    for bad in ("2030", "2030X", "W2030", "2030W ", "2030w", 2030, MARKER):
        with pytest.raises(SourceChanged, match="termId"):
            parse.parse_certificates(changed("certificates.json", (*CERT, "course", "termId"), bad))


@pytest.mark.parametrize("value", [None, "", "x", 3, [1]])
def test_not_numeric_means_no_gpa_value(value: object) -> None:
    path: Path_ = ("certificates", "2030W", 0, "grade", "gpaValue")
    assert parse.parse_certificates(changed("certificates.json", path, value))[2].gpa_value is None


@pytest.mark.parametrize("value", ["2", True, float("nan"), float("inf"), 10**400, [2]])
def test_gpa_value_must_be_a_number(value: object) -> None:
    with pytest.raises(SourceChanged, match="gpaValue"):
        parse.parse_certificates(changed("certificates.json", (*CERT, "grade", "gpaValue"), value))


def test_gpa_value_may_be_fractional_and_flags_are_kept() -> None:
    data = changed("certificates.json", (*CERT, "grade", "gpaValue"), 2.5)
    assert parse.parse_certificates(data)[1].gpa_value == 2.5
    for flag, name in (("positive", "positive"), ("gpaRelevant", "gpa_relevant")):
        for value in (True, False):
            data = changed("certificates.json", (*CERT, "grade", flag), value)
            assert getattr(parse.parse_certificates(data)[1], name) is value


def test_grade_text_is_verbatim() -> None:
    for text in ("2", "Sehr  gut", "gut (2)"):
        data = changed("certificates.json", (*CERT, "grade", "description"), text)
        assert parse.parse_certificates(data)[1].grade == text


def test_only_recognised_courses_may_lack_a_number() -> None:
    for blank in ("", None):
        data = changed(
            "certificates.json", ("certificates", "2030W", 1, "course", "courseNr"), blank
        )
        assert parse.parse_certificates(data)[3].lva_nr is None
        with pytest.raises(SourceChanged, match="courseNr"):
            parse.parse_certificates(
                changed("certificates.json", (*CERT, "course", "courseNr"), blank)
            )
    data = changed(
        "certificates.json", ("certificates", "2030W", 1, "course", "courseNr"), "111222"
    )
    assert parse.parse_certificates(data)[3].lva_nr == "111.222"
    assert parse.parse_certificates(data)[3].recognised


def test_unknown_certificate_type_is_kept() -> None:
    data = changed("certificates.json", (*CERT, "type"), "BRAND_NEW")
    assert parse.parse_certificates(data)[1].recognised is False
    data["certificates"]["2031S"][1]["course"]["courseNr"] = ""
    assert parse.parse_certificates(data)[1].lva_nr is None


@pytest.mark.parametrize(
    "value",
    ["", " ", "2031-02-30", "2031-13-01", "2031-07-01T00:00:00", "20310701", "01.07.2031", "soon"],
)
def test_exam_date_must_be_a_date(value: str) -> None:
    with pytest.raises(SourceChanged, match="examDate"):
        parse.parse_certificates(changed("certificates.json", (*CERT, "examDate"), value))


@pytest.mark.parametrize("number", ["12345", "1234567", "123.456", "12A456", " 123456", "١٢٣٤٥٦"])
def test_course_number_format(number: str) -> None:
    for fixture, path in (
        ("certificates.json", (*CERT, "course", "courseNr")),
        ("assignments.json", (*COURSE, "courseNr")),
        ("exams.json", (1, "courseNr")),
    ):
        with pytest.raises(SourceChanged, match="courseNr") as info:
            PARSERS[fixture](changed(fixture, path, number))
        assert number not in str(info.value)


def test_repeated_ids_raise() -> None:
    """The second row would silently replace the first one later."""
    data = load("certificates.json")
    data["certificates"]["2030W"].append(copy.deepcopy(data["certificates"]["2031S"][0]))
    with pytest.raises(SourceChanged, match="repeats the uniqueId"):
        parse.parse_certificates(data)
    for fixture, key in (
        ("assignments.json", "courseNr"),
        ("exams.json", "examId"),
        ("available_terms.json", "termId"),
    ):
        rows = load(fixture)
        with pytest.raises(SourceChanged, match=f"repeats the {key}"):
            PARSERS[fixture]([*rows, rows[0]])


# --- courses -------------------------------------------------------------------------------


def test_parse_assignments() -> None:
    lecture, exercise, combined = parse_assignments(load("assignments.json"))
    assert lecture == CourseItem(
        source="myjku",
        source_id="2030W-123456",
        name="Erfundene Algebra",
        lva_nrs=("123.456",),
        term="2030W",
        url="https://moodle.jku.at/course/view.php?id=90001",
        course_type="VL",
        ects=3.0,
        lecturers=("Erika Beispiel", "Max Muster-Erfunden"),
        hours_per_week=2.5,
        code="123ERFALGV30",
    )
    assert (exercise.source_id, exercise.lva_nrs) == ("2030W-12345a", ("123.45A",))
    assert exercise.lecturers == ("Erika Beispiel",)  # assistants may be students
    assert (exercise.url, exercise.ects, exercise.hours_per_week) == (None, 1.5, 1.0)

    assert (combined.lecturers, combined.code, combined.hours_per_week) == ((), None, None)
    assert combined.url is None  # not moodle.jku.at
    assert type(combined.ects) is float


def test_no_assignments() -> None:
    assert parse_assignments([]) == []


@pytest.mark.parametrize("term_id", ["2031S", "2030w", ""])
def test_assignments_of_another_term(term_id: str) -> None:
    with pytest.raises(SourceChanged, match="termId"):
        parse_assignments(changed("assignments.json", (*COURSE, "termId"), term_id))
    with pytest.raises(SourceChanged, match="requested term"):
        parse.parse_assignments(load("assignments.json"), "2031S")


@pytest.mark.parametrize(
    ("first", "last", "expected"),
    [
        ("Erika", "Beispiel", "Erika Beispiel"),
        (" Erika ", "von  Beispiel", "Erika von Beispiel"),
        (None, "Beispiel", "Beispiel"),
        ("", "Beispiel", "Beispiel"),
        ("Erika", None, "Erika"),
    ],
)
def test_lecturer_names(first: str | None, last: str | None, expected: str) -> None:
    person = {"firstName": first, "lastName": last}
    data = changed("assignments.json", (*COURSE, "headTeachers"), [person])
    assert parse_assignments(data)[1].lecturers == (expected,)


@pytest.mark.parametrize("blank", [None, "", " "])
def test_nameless_lecturer_raises(blank: str | None) -> None:
    person = {"firstName": blank, "lastName": blank}
    with pytest.raises(SourceChanged, match=r"headTeachers\[0\] has neither"):
        parse_assignments(changed("assignments.json", (*COURSE, "headTeachers"), [person]))


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("https://moodle.jku.at/course/view.php?id=1&x=%20#y", True),
        ("https://moodle.jku.at", True),
        ("HTTPS://MOODLE.JKU.AT/", True),
        ("http://moodle.jku.at/course/view.php?id=1", False),
        ("https://moodle.jku.at.example.org/", False),
        ("https://moodle.jku.at@example.org/", False),
        ("https://moodle.jku.at:pw@example.org/", False),
        ("https://moodle.jku.at:8443/", False),
        ("https://moodle.jku.at\\@example.org/", False),
        ("https://moodleXjku.at/", False),
        ("https://x.moodle.jku.at/", False),
        ("https://example.org/https://moodle.jku.at/", False),
        ("//moodle.jku.at/", False),
        ("https://moodle.jku.at/a b", False),
        ("https://moodle.jku.at/\n", False),
        (" https://moodle.jku.at/", False),
        ("javascript:alert(1)//https://moodle.jku.at/", False),
        ("", False),
    ],
)
def test_moodle_url(url: str, kept: bool) -> None:
    data = changed("assignments.json", (1, "moodleUrl"), url)
    assert parse_assignments(data)[1].url == (url if kept else None)


# --- exams ---------------------------------------------------------------------------------


def test_parse_exams() -> None:
    first, second, third = parse.parse_exams(load("exams.json"))
    assert first == ExamItem(
        source="myjku",
        source_id="80001",
        title="Erfundene Algebra",
        start=datetime(2030, 10, 26, 6, 30, tzinfo=UTC),  # summer time
        end=datetime(2030, 10, 26, 8, 0, tzinfo=UTC),
        lva_nr="123.456",
        term="2030W",
        course_type="VO",
        location="HS 1",
        mode="WRITTEN",
        registration_state="SIGNON",
        registration_begin=datetime(2030, 9, 29, 22, 0, tzinfo=UTC),
        registration_end=datetime(2030, 10, 24, 21, 59, tzinfo=UTC),
        unregister_deadline=datetime(2030, 10, 25, 21, 59, tzinfo=UTC),
        registrations=12,
        max_registrations=100,
        past=True,
    )
    assert second.start == datetime(2031, 1, 31, 7, 30, tzinfo=UTC)  # winter time
    assert second.unregister_deadline == datetime(2031, 1, 30, 22, 59, tzinfo=UTC)
    assert (second.title, second.lva_nr) == ("Erfundene Algebra", "123.45A")
    assert second.location == "HS 1 /  HS 2"  # as given
    assert second.registrations == 0  # known to be zero, not unknown
    assert second.max_registrations == 7
    assert second.past is False

    assert third == ExamItem(
        source="myjku",
        source_id="80003",
        title="Ausgedachte Systeme",
        start=datetime(2031, 7, 1, 11, 45, tzinfo=UTC),
        end=None,
        lva_nr="987.654",
        term="2030W",
    )
    for exam in (first, second, third):
        assert exam.start.tzinfo is UTC


def test_no_exams() -> None:
    assert parse.parse_exams([]) == []


@pytest.mark.parametrize("state", ["SIGNON", "irgendwas Neues", "signon"])
def test_registration_state_is_raw(state: str) -> None:
    data = changed("exams.json", (1, "examRegistrationState"), state)
    assert parse.parse_exams(data)[1].registration_state == state


TIME_FIELDS: list[tuple[Path_, str]] = [
    ((1, "examDateBegin"), "start"),
    ((1, "examDateEnd"), "end"),
    ((*PERIOD, "examRegistrationBegin"), "registration_begin"),
    ((*PERIOD, "examRegistrationEnd"), "registration_end"),
    ((*PERIOD, "examUnregistrationDeadline"), "unregister_deadline"),
]


@pytest.mark.parametrize(("path", "attribute"), TIME_FIELDS)
@pytest.mark.parametrize(
    ("local", "utc"),
    [
        ("2031-03-30T01:59:59", datetime(2031, 3, 30, 0, 59, 59, tzinfo=UTC)),
        ("2031-03-30T03:00:00", datetime(2031, 3, 30, 1, 0, tzinfo=UTC)),
        ("2030-10-27T01:59:59", datetime(2030, 10, 26, 23, 59, 59, tzinfo=UTC)),
        ("2030-10-27T02:30:00", datetime(2030, 10, 27, 0, 30, tzinfo=UTC)),  # the first of two
        ("2030-10-27T03:00:00", datetime(2030, 10, 27, 2, 0, tzinfo=UTC)),
        ("2030-12-31T00:30:00", datetime(2030, 12, 30, 23, 30, tzinfo=UTC)),
        ("9999-12-31T23:59:59", datetime(9999, 12, 31, 22, 59, 59, tzinfo=UTC)),
    ],
)
def test_vienna_time(path: Path_, attribute: str, local: str, utc: datetime) -> None:
    value = getattr(parse.parse_exams(changed("exams.json", path, local))[1], attribute)
    assert value == utc
    assert value.tzinfo is UTC


def test_duration_across_the_end_of_summer_time() -> None:
    data = changed("exams.json", (1, "examDateBegin"), "2030-10-27T01:00:00")
    data[1]["examDateEnd"] = "2030-10-27T04:00:00"
    exam = parse.parse_exams(data)[1]
    assert exam.end is not None
    assert exam.end - exam.start == timedelta(hours=4)


@pytest.mark.parametrize(("path", "_attribute"), TIME_FIELDS)
@pytest.mark.parametrize(
    "value",
    [
        "2030-10-26",
        "2030-10-26T08:30",
        "2030-10-26 08:30:00",
        "2030-10-26T08:30:00Z",
        "2030-10-26T08:30:00+02:00",
        "2030-10-26T25:00:00",
        "2030-02-30T08:30:00",
        "0001-01-01T00:00:00",
        "soon",
    ],
)
def test_unexpected_time_formats(path: Path_, _attribute: str, value: str) -> None:
    with pytest.raises(SourceChanged, match=str(path[-1])) as info:
        parse.parse_exams(changed("exams.json", path, value))
    assert value not in str(info.value)


@pytest.mark.parametrize("value", ["80001", 8.0, True])
def test_exam_id_is_a_whole_number(value: object) -> None:
    with pytest.raises(SourceChanged, match="examId"):
        parse.parse_exams(changed("exams.json", (1, "examId"), value))


# --- term info -----------------------------------------------------------------------------


def test_parse_term_info() -> None:
    assert parse.parse_term_info(load("term_info.json")) == parse.TermInfo(
        term="2030W",
        begin=date(2030, 10, 1),
        end=date(2031, 2, 28),
        courses_begin=date(2030, 10, 7),
        courses_end=date(2031, 1, 31),
        assignment_count=3,
        ects_sum=8.5,
    )


def test_term_info_dates_may_have_a_time() -> None:
    data = changed("term_info.json", ("termEnd",), "2031-02-28T23:59:59")
    end = parse.parse_term_info(data).end
    assert end == date(2031, 2, 28)
    assert type(end) is date
    for bad in ("2031-02-28T23:59:59Z", "2031-02-29T00:00:00", "28.02.2031", ""):
        with pytest.raises(SourceChanged, match="termEnd"):
            parse.parse_term_info(changed("term_info.json", ("termEnd",), bad))


# --- studies -------------------------------------------------------------------------------


def test_parse_studies() -> None:
    assert parse.parse_studies(load("studies.json")) == parse.Study(
        title="Erfundene Studien",
        study_code="902",
        curriculum_id=4711,
        version_term="2030W",
        steop_completed=True,
        inscription_state="ENROLLED",
    )


def test_preferred_option_is_chosen() -> None:
    data = load("studies.json")
    first, second = data[1]["studyPartOptions"]
    first["isPreferredStudyPartOption"], second["isPreferredStudyPartOption"] = True, False
    assert parse.parse_studies(data).curriculum_id == 4710


def test_ended_study_is_not_chosen_wherever_it_is() -> None:
    data = load("studies.json")
    assert parse.parse_studies(data[::-1]).curriculum_id == 4711
    data[0]["studyDesc"]["studyEnd"] = None
    assert parse.parse_studies(data).curriculum_id == 4700  # two active ones: the first


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.clear(),
        lambda data: data.pop(1),
        lambda data: data[1]["studyDesc"].update(studyEnd="2031-09-30"),
        lambda data: data[1]["studyPartOptions"].clear(),
    ],
)
def test_no_active_preferred_study(change: Callable[[Any], object]) -> None:
    data = load("studies.json")
    change(data)
    with pytest.raises(SourceChanged, match="isPreferredStudyPartOption"):
        parse.parse_studies(data)


# --- StEOP ---------------------------------------------------------------------------------


def test_parse_steop() -> None:
    assert parse.parse_steop(load("steop.json")) == parse.Steop("ACTIVE", 7.5, 12.5)


def test_steop_sums_all_groups_of_all_steops() -> None:
    data = load("steop.json")
    data["steops"].append(copy.deepcopy(data["steops"][0]))
    assert parse.parse_steop(data) == parse.Steop("ACTIVE", 15.0, 25.0)


def test_steop_values_count_independently() -> None:
    data = changed("steop.json", (*GROUP, "requiredEcts"), None)
    assert parse.parse_steop(data) == parse.Steop("ACTIVE", 7.5, 5.0)


def test_steop_without_values_is_unknown_not_zero() -> None:
    data = load("steop.json")
    data["steops"][0]["steopGroups"] = data["steops"][0]["steopGroups"][3:]
    assert parse.parse_steop(data) == parse.Steop("ACTIVE", None, None)
    assert parse.parse_steop({"steopState": "X", "steops": []}) == parse.Steop("X", None, None)
    data = changed("steop.json", ("steops", 0, "steopGroups", 3, "completedEcts"), 0)
    data["steops"][0]["steopGroups"] = data["steops"][0]["steopGroups"][3:]
    assert parse.parse_steop(data) == parse.Steop("ACTIVE", 0.0, None)


def test_steop_sum_has_no_rounding_noise() -> None:
    data = load("steop.json")
    groups = data["steops"][0]["steopGroups"]
    for group in groups:
        group["completedEcts"] = 0.1
    groups.extend(copy.deepcopy(groups[:2]) * 3)
    assert parse.parse_steop(data).done_ects == 1.0


# --- terms ---------------------------------------------------------------------------------

KINDS = [
    "availability",
    "semester",
    "extendedSemester",
    "admissions",
    "normalPayment",
    "courses",
    "coursesAllocation",
    "mainRegistration",
    "studentStandardTerm",
    "studentAndGuestAvailability",
]


def test_parse_terms() -> None:
    summer, winter = parse.parse_terms(load("available_terms.json"))
    assert (summer.term, winter.term) == ("2031S", "2030W")
    for term in (summer, winter):
        assert [p.kind for p in term.periods] == KINDS
    assert summer.periods[7] == parse.Period(
        "mainRegistration", date(2031, 3, 8), date(2031, 9, 18)
    )
    assert winter.periods[1] == parse.Period("semester", date(2030, 10, 2), date(2031, 2, 12))
    assert type(winter.periods[1].start) is date
    assert parse.parse_terms([]) == []


def test_new_periods_are_included() -> None:
    dates = {"startDate": "2030-01-01", "endDate": "2030-01-02", "extra": 1}
    data = changed("available_terms.json", (1, "brandNewPeriod"), dates)
    data[1]["periodOfSomething"] = MARKER
    new = parse.Period("brandNew", date(2030, 1, 1), date(2030, 1, 2))
    assert parse.parse_terms(data)[1].periods[-1] == new


@pytest.mark.parametrize("empty", [None, {"startDate": None, "endDate": None}])
def test_unpublished_period_is_left_out(empty: object) -> None:
    data = changed("available_terms.json", (1, "mainRegistrationPeriod"), empty)
    kinds = [p.kind for p in parse.parse_terms(data)[1].periods]
    assert kinds == [k for k in KINDS if k != "mainRegistration"]


@pytest.mark.parametrize(
    "broken",
    [
        "2030W",
        [],
        {},
        {"startDate": None},
        {"startDate": "2030-01-01", "endDate": None},
        {"startDate": None, "endDate": "2030-01-01"},
        {"startDate": "2030-01-01T00:00:00", "endDate": "2030-01-01"},
        {"startDate": "2030-01-01", "endDate": "2030-13-01"},
    ],
)
def test_broken_period(broken: object) -> None:
    with pytest.raises(SourceChanged, match=r"availableTerms\[1\]\.mainRegistrationPeriod"):
        parse.parse_terms(changed("available_terms.json", (1, "mainRegistrationPeriod"), broken))


def test_term_without_any_period_field() -> None:
    with pytest.raises(SourceChanged, match=r"availableTerms\[0\] has no \*Period field"):
        parse.parse_terms([{"termId": "2030W"}])


# --- facts ---------------------------------------------------------------------------------


def test_facts_survive_storage() -> None:
    """Exactly what the database does: JSON text and back."""
    steop = parse.parse_steop(load("steop.json"))
    info = parse.parse_term_info(load("term_info.json"))
    study = parse.parse_studies(load("studies.json"))
    unknown = parse.Steop("ACTIVE", None, None)
    facts: list[Any] = [steop, unknown, info, study]
    facts += parse.parse_terms(load("available_terms.json"))
    facts.append(parse.TermDates("2030W", ()))
    for fact in facts:
        stored = json.loads(json.dumps(fact.to_json()))
        assert stored == fact.to_json()
        assert type(fact).from_json(stored) == fact


def test_stored_form() -> None:
    assert parse.parse_term_info(load("term_info.json")).to_json() == {
        "term": "2030W",
        "begin": "2030-10-01",
        "end": "2031-02-28",
        "courses_begin": "2030-10-07",
        "courses_end": "2031-01-31",
        "assignment_count": 3,
        "ects_sum": 8.5,
    }
    term = parse.TermDates("2030W", (parse.Period("x", date(2030, 1, 1), date(2030, 1, 2)),))
    assert term.to_json() == {
        "term": "2030W",
        "periods": [{"kind": "x", "start": "2030-01-01", "end": "2030-01-02"}],
    }


@pytest.mark.parametrize("cls", [parse.TermInfo, parse.Study, parse.Steop, parse.TermDates])
def test_unknown_stored_form_is_refused(cls: Any) -> None:
    with pytest.raises(KeyError):
        cls.from_json({})


# --- found on real data (2026-11-30) ----------------------------------------------------------


def _real(name: str) -> Any:
    path = Path(__file__).parents[1] / "fixtures" / "myjku" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _study_options(data: Any) -> list[Any]:
    return [o for s in data if s["studyDesc"]["studyEnd"] is None for o in s["studyPartOptions"]]


def test_single_option_counts_even_when_not_marked_preferred() -> None:
    data = _real("studies")
    active = next(s for s in data if s["studyDesc"]["studyEnd"] is None)
    active["studyPartOptions"] = active["studyPartOptions"][:1]
    active["studyPartOptions"][0]["isPreferredStudyPartOption"] = False
    option = active["studyPartOptions"][0]
    assert parse.parse_studies([active]).curriculum_id == option["curriculumId"]


def test_several_options_without_a_preferred_one_are_not_guessed() -> None:
    data = _real("studies")
    active = next(s for s in data if s["studyDesc"]["studyEnd"] is None)
    option = {**active["studyPartOptions"][0], "isPreferredStudyPartOption": False}
    active["studyPartOptions"] = [option, {**option, "curriculumId": 999}]
    with pytest.raises(SourceChanged):
        parse.parse_studies([active])


def test_seat_limit_comes_from_the_number_not_from_the_indicator() -> None:
    row = _real("exams")[0]

    def limit(value: int, indicator: bool) -> int | None:
        period = {
            **row["examRegistrationPeriod"],
            "maxRegistrations": value,
            "maxRegistrationsIndicator": indicator,
        }
        (exam,) = parse.parse_exams([{**row, "examRegistrationPeriod": period}])
        return exam.max_registrations

    assert (limit(30, False), limit(30, True)) == (30, 30)
    assert (limit(0, False), limit(0, True)) == (None, None)


def test_recognised_certificate_type_name() -> None:
    rows = [c for v in _real("certificates")["certificates"].values() for c in v]
    assert {c["type"] for c in rows} == {"COURSE_CERTIFICATE", "RECOGNIZED_COURSE_CERTIFICATE"}
    assert sum(g.recognised for g in parse.parse_certificates(_real("certificates"))) == 1

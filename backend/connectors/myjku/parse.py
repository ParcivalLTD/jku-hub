"""Pure parsers for myJKU responses (no I/O).

Shapes: docs/research/myjku-shapes.md and docs/endpoints.md section 2. Every field used here must
be present; null is accepted only where the result can say "unknown". Anything else raises
``SourceChanged`` naming the field, even for a single bad row, so no row silently disappears.
Unknown extra fields are ignored. Error messages name fields and positions only, never response
values.

Local times without offset mean Europe/Vienna and are returned in UTC, which keeps comparisons
and durations right across DST.

Privacy: only the fields below are read. ``assistantTeachers`` is left out on purpose, because it
may name students (tutors).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Any, Self
from zoneinfo import ZoneInfo

from backend.connectors.base import CourseItem, ExamItem, GradeItem, SourceChanged

SOURCE = "myjku"

_VIENNA = ZoneInfo("Europe/Vienna")
_TERM = re.compile(r"[0-9]{4}[WS]")
_COURSE_NR = re.compile(r"[0-9]{3}[0-9A-Za-z]{3}")  # like the KUSSS feed: ends may be letters
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_LOCAL_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")
_MOODLE_URL = re.compile(r"https://moodle\.jku\.at(?:[/?#][!-~]*)?", re.IGNORECASE)

# --- grades --------------------------------------------------------------------------------

_COURSE_CERTIFICATE = "COURSE_CERTIFICATE"
_RECOGNISED = "RECOGNIZED_COURSE_CERTIFICATE"


def parse_certificates(data: object) -> list[GradeItem]:
    """``GET /api2/student/certificates``: all grades, in the order given.

    Grades are passed on as given, never converted. A grade that is not ``numeric`` has no
    ``gpa_value``, whatever the response says; one that is numeric and GPA-relevant must have it.
    """
    response = _obj(data, "certificates response")
    groups, _ = _child(response, "certificates", "certificates response")
    grades = []
    for n, (key, rows) in enumerate(groups.items()):
        group = f"certificates.{key if _TERM.fullmatch(key) else f'group{n}'}"
        for i, raw in enumerate(_as_list(rows, group)):
            where = f"{group}[{i}]"
            grades.append(_certificate(_obj(raw, where), key, where))
    return _unique(grades, "certificates", "uniqueId")


def _certificate(row: Mapping[str, Any], group_key: str, where: str) -> GradeItem:
    kind = _str(row, "type", where)
    grade, in_grade = _child(row, "grade", where)
    course, in_course = _child(row, "course", where)

    numeric = _bool(grade, "numeric", in_grade)
    gpa_relevant = _bool(grade, "gpaRelevant", in_grade)
    gpa_value = _opt_float(grade, "gpaValue", in_grade) if numeric else None
    if numeric and gpa_relevant and gpa_value is None:
        raise _wrong_type(f"{in_grade}.gpaValue", "a number")

    term_id = course.get("termId")
    if term_id is None or term_id == "":
        term = _as_term(group_key, f"the group key of {where}")
    else:
        term = _as_term(term_id, f"{in_course}.termId")

    # Recognised courses have an empty number. Other kinds than these two have not been seen, so
    # only the ordinary one must have a number.
    if kind != _COURSE_CERTIFICATE and _opt_str(course, "courseNr", in_course) is None:
        lva_nr = None
    else:
        lva_nr = _lva_nr(course, in_course)

    return GradeItem(
        source=SOURCE,
        source_id=_str(row, "uniqueId", where),
        title=_title(course, in_course),
        grade=_str(grade, "description", in_grade),
        grade_short=_opt_str(grade, "shortForm", in_grade),
        numeric=numeric,
        positive=_bool(grade, "positive", in_grade),
        gpa_relevant=gpa_relevant,
        gpa_value=gpa_value,
        ects=_float(row, "ects", where),
        graded_on=_date(row, "examDate", where),
        course_type=_course_type(course, in_course),
        lva_nr=lva_nr,
        term=term,
        recognised=kind == _RECOGNISED,
    )


# --- courses -------------------------------------------------------------------------------


def parse_assignments(data: object, term: str) -> list[CourseItem]:
    """``GET /api2/assignment/{term}``: my courses of one term.

    The meaning of the rows' ``assigned`` flag is not verified, so every row counts.
    """
    courses = []
    for i, raw in enumerate(_as_list(data, "assignments")):
        where = f"assignments[{i}]"
        row = _obj(raw, where)
        outer, in_outer = _child(row, "studentAssignmentCourse", where)
        course, in_course = _child(outer, "course", in_outer)
        if _term(course, "termId", in_course) != term:
            raise _wrong_type(f"{in_course}.termId", "the requested term")
        course_class, in_class = _child(course, "courseClass", in_course)
        variant, in_variant = _child(course, "courseClassVariant", in_course)
        lva_nr = _lva_nr(course, in_course)
        courses.append(
            CourseItem(
                source=SOURCE,
                source_id=f"{term}-{_str(course, 'courseNr', in_course)}",
                name=_title(course, in_course),
                lva_nrs=(lva_nr,),
                term=term,
                url=_moodle_url(row, where),
                course_type=_course_type(course, in_course),
                ects=_opt_float(course_class, "ects", in_class),
                lecturers=tuple(
                    _person(teacher, f"{in_course}.headTeachers[{j}]")
                    for j, teacher in enumerate(_list(course, "headTeachers", in_course))
                ),
                hours_per_week=_opt_float(course_class, "hoursPerWeek", in_class),
                code=_opt_str(variant, "shortForm", in_variant),
            )
        )
    return _unique(courses, "assignments", "courseNr")


def _person(raw: object, where: str) -> str:
    person = _obj(raw, where)
    names = [_opt_str(person, key, where) for key in ("firstName", "lastName")]
    name = _plain(" ".join(n for n in names if n is not None))
    if not name:
        raise SourceChanged(f"myJKU response changed: {where} has neither firstName nor lastName")
    return name


def _moodle_url(row: Mapping[str, Any], where: str) -> str | None:
    url = _opt_str(row, "moodleUrl", where)
    return url if url is not None and _MOODLE_URL.fullmatch(url) else None


# --- exams ---------------------------------------------------------------------------------


def parse_exams(data: object) -> list[ExamItem]:
    """``GET /api2/exam/course?selected=ASSIGNMENTS``: exams of my courses.

    Real data (2026-11-30): ``maxRegistrationsIndicator`` was true exactly for the exam that was
    full, so it says nothing about the limit and is ignored. A limit of 0 is read as "none".
    ``examRegistrationState`` is passed on raw.
    """
    exams = []
    for i, raw in enumerate(_as_list(data, "exams")):
        where = f"exams[{i}]"
        exam = _obj(raw, where)
        period, in_period = _child(exam, "examRegistrationPeriod", where)
        maximum = _opt_int(period, "maxRegistrations", in_period)
        exams.append(
            ExamItem(
                source=SOURCE,
                source_id=str(_int(exam, "examId", where)),
                title=_plain(_str(exam, "courseClassVariantTitle", where)),
                start=_local_time(exam, "examDateBegin", where),
                end=_opt_local_time(exam, "examDateEnd", where),
                lva_nr=_lva_nr(exam, where),
                term=_term(exam, "termId", where),
                course_type=_opt_str(exam, "courseType", where),
                location=_opt_str(exam, "location", where),
                mode=_opt_str(exam, "examMode", where),
                registration_state=_opt_str(exam, "examRegistrationState", where),
                registration_begin=_opt_local_time(period, "examRegistrationBegin", in_period),
                registration_end=_opt_local_time(period, "examRegistrationEnd", in_period),
                unregister_deadline=_opt_local_time(
                    period, "examUnregistrationDeadline", in_period
                ),
                registrations=_opt_int(period, "activeRegsCount", in_period),
                max_registrations=maximum or None,
                past=_bool(exam, "pastExamIndicator", where),
            )
        )
    return _unique(exams, "exams", "examId")


# --- facts ---------------------------------------------------------------------------------
# ``to_json`` gives (part of) a Fact value; ``from_json`` reads back only what ``to_json`` wrote.


@dataclass(frozen=True, slots=True)
class TermInfo:
    """The current term."""

    term: str
    begin: date
    end: date
    courses_begin: date
    courses_end: date
    assignment_count: int
    ects_sum: float

    def to_json(self) -> dict[str, Any]:
        return _json(asdict(self))

    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> Self:
        return cls(
            term=value["term"],
            begin=date.fromisoformat(value["begin"]),
            end=date.fromisoformat(value["end"]),
            courses_begin=date.fromisoformat(value["courses_begin"]),
            courses_end=date.fromisoformat(value["courses_end"]),
            assignment_count=value["assignment_count"],
            ects_sum=value["ects_sum"],
        )


def parse_term_info(data: object) -> TermInfo:
    """``GET /api2/calendar/cockpit/termInfo``.

    Whether its dates carry a time of day is not recorded, so both forms are accepted and the
    local date is kept.
    """
    where = "termInfo"
    info = _obj(data, where)
    return TermInfo(
        term=_term(info, "termId", where),
        begin=_date(info, "termBegin", where, time_allowed=True),
        end=_date(info, "termEnd", where, time_allowed=True),
        courses_begin=_date(info, "termCoursesBegin", where, time_allowed=True),
        courses_end=_date(info, "termCoursesEnd", where, time_allowed=True),
        assignment_count=_int(info, "assignmentCount", where),
        ects_sum=_float(info, "ectsSum", where),
    )


@dataclass(frozen=True, slots=True)
class Study:
    """The study programme the owner is enrolled in."""

    title: str
    study_code: str  # studyPartCode
    curriculum_id: int  # for GET /api2/student/steop/{curriculumId}
    version_term: str  # version of the Studienplan, e.g. "2030W"
    steop_completed: bool
    inscription_state: str  # raw; possible values are not known

    def to_json(self) -> dict[str, Any]:
        return _json(asdict(self))

    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> Self:
        return cls(
            title=value["title"],
            study_code=value["study_code"],
            curriculum_id=value["curriculum_id"],
            version_term=value["version_term"],
            steop_completed=value["steop_completed"],
            inscription_state=value["inscription_state"],
        )


def parse_studies(data: object) -> Study:
    """``GET /api2/student/studies``: the preferred option of the active study.

    Real data (2026-11-30): the only option of the only study is not marked preferred, so a
    single option counts as it is. Several options without a preferred one are not guessed.
    ASSUMED: a study is active while ``studyEnd`` is null. If several active studies have a
    preferred option, the first one counts, in the order myJKU lists them.
    """
    chosen: list[Study] = []
    others: list[Study] = []
    for i, raw in enumerate(_as_list(data, "studies")):
        where = f"studies[{i}]"
        study = _obj(raw, where)
        desc, in_desc = _child(study, "studyDesc", where)
        active = _opt_str(desc, "studyEnd", in_desc) is None
        for j, raw_option in enumerate(_list(study, "studyPartOptions", where)):
            in_option = f"{where}.studyPartOptions[{j}]"
            option = _obj(raw_option, in_option)
            preferred = _bool(option, "isPreferredStudyPartOption", in_option)
            if not active:
                continue
            part, in_part = _child(option, "studyPartDesc", in_option)
            (chosen if preferred else others).append(
                Study(
                    title=_plain(_str(part, "studyPartTitle", in_part)),
                    study_code=_str(part, "studyPartCode", in_part),
                    curriculum_id=_int(option, "curriculumId", in_option),
                    version_term=_str(part, "studyPartTerm", in_part),
                    steop_completed=_bool(desc, "steopCompleted", in_desc),
                    inscription_state=_str(desc, "inscriptionState", in_desc),
                )
            )
    if not chosen and len(others) == 1:
        return others[0]
    if not chosen:
        raise SourceChanged(
            "myJKU response changed: studies has no active study (studyEnd null) with an option "
            "marked isPreferredStudyPartOption"
        )
    return chosen[0]


@dataclass(frozen=True, slots=True)
class Steop:
    """StEOP progress. A sum is None if no group has a value."""

    state: str  # raw; possible values are not known
    done_ects: float | None
    required_ects: float | None

    def to_json(self) -> dict[str, Any]:
        return _json(asdict(self))

    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> Self:
        return cls(
            state=value["state"],
            done_ects=value["done_ects"],
            required_ects=value["required_ects"],
        )


def parse_steop(data: object) -> Steop:
    """``GET /api2/student/steop/{curriculumId}``.

    Sums run over the top-level groups. ``subSteopGroups`` was empty when verified and is not
    counted, because a parent group may already include it.
    """
    where = "steop"
    response = _obj(data, where)
    done: list[float] = []
    required: list[float] = []
    for i, raw in enumerate(_list(response, "steops", where)):
        in_steop = f"{where}.steops[{i}]"
        for j, raw_group in enumerate(_list(_obj(raw, in_steop), "steopGroups", in_steop)):
            in_group = f"{in_steop}.steopGroups[{j}]"
            group = _obj(raw_group, in_group)
            for key, values in (("completedEcts", done), ("requiredEcts", required)):
                value = _opt_float(group, key, in_group)
                if value is not None:
                    values.append(value)
    return Steop(
        state=_str(response, "steopState", where),
        done_ects=math.fsum(done) if done else None,
        required_ects=math.fsum(required) if required else None,
    )


@dataclass(frozen=True, slots=True)
class Period:
    kind: str  # field name without "Period", e.g. "semester", "mainRegistration"
    start: date
    end: date


@dataclass(frozen=True, slots=True)
class TermDates:
    """All published periods of one term."""

    term: str
    periods: tuple[Period, ...]

    def to_json(self) -> dict[str, Any]:
        return {"term": self.term, "periods": [_json(asdict(p)) for p in self.periods]}

    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> Self:
        return cls(
            term=value["term"],
            periods=tuple(
                Period(
                    kind=p["kind"],
                    start=date.fromisoformat(p["start"]),
                    end=date.fromisoformat(p["end"]),
                )
                for p in value["periods"]
            ),
        )


def parse_terms(data: object) -> list[TermDates]:
    """``GET /api2/student/availableTerms``: every ``*Period`` field, in the order given.

    A null period, or one with both dates null, is treated as not published and left out.
    """
    terms: list[TermDates] = []
    for i, raw in enumerate(_as_list(data, "availableTerms")):
        where = f"availableTerms[{i}]"
        row = _obj(raw, where)
        term = _term(row, "termId", where)
        if any(term == earlier.term for earlier in terms):
            raise _repeated(where, "termId")
        keys = [key for key in row if key.endswith("Period")]
        if not keys:
            raise SourceChanged(f"myJKU response changed: {where} has no *Period field")
        periods = (_period(row, key, where) for key in keys)
        terms.append(TermDates(term, tuple(p for p in periods if p is not None)))
    return terms


def _period(row: Mapping[str, Any], key: str, where: str) -> Period | None:
    if row[key] is None:
        return None
    period, in_period = _child(row, key, where)
    if all([_field(period, name, in_period) is None for name in ("startDate", "endDate")]):
        return None
    return Period(
        kind=key.removesuffix("Period"),
        start=_date(period, "startDate", in_period),
        end=_date(period, "endDate", in_period),
    )


def _json(values: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in values.items()}


# --- shared course fields ------------------------------------------------------------------


def _title(course: Mapping[str, Any], where: str) -> str:
    """``courseClassVariant.title``; ``courseClass.name`` only describes the course type."""
    variant, in_variant = _child(course, "courseClassVariant", where)
    return _plain(_str(variant, "title", in_variant))


def _course_type(course: Mapping[str, Any], where: str) -> str | None:
    course_class, in_class = _child(course, "courseClass", where)
    return _opt_str(course_class, "courseClassType", in_class)


def _lva_nr(obj: Mapping[str, Any], where: str) -> str:
    """The course number with a dot: 123456 becomes 123.456."""
    number = _str(obj, "courseNr", where)
    if not _COURSE_NR.fullmatch(number):
        raise _wrong_type(f"{where}.courseNr", "a 6-character course number")
    return f"{number[:3]}.{number[3:].upper()}"


# --- field access --------------------------------------------------------------------------


def _wrong_type(path: str, expected: str) -> SourceChanged:
    return SourceChanged(f"myJKU response changed: {path} is not {expected}")


def _repeated(where: str, key: str) -> SourceChanged:
    return SourceChanged(f"myJKU response changed: {where} repeats the {key} of an earlier row")


def _unique[T: (GradeItem, CourseItem, ExamItem)](items: list[T], what: str, key: str) -> list[T]:
    """Rows with the same id would overwrite each other later, i.e. one would disappear."""
    seen: set[str] = set()
    for i, item in enumerate(items):
        if item.source_id in seen:
            raise _repeated(f"{what} row {i}", key)
        seen.add(item.source_id)
    return items


def _obj(value: object, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _wrong_type(where, "an object")
    return value


def _as_list(value: object, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise _wrong_type(where, "a list")
    return value


def _field(obj: Mapping[str, Any], key: str, where: str) -> object:
    if key not in obj:
        raise SourceChanged(f"myJKU response changed: required field {where}.{key} is missing")
    return obj[key]


def _child(obj: Mapping[str, Any], key: str, where: str) -> tuple[dict[str, Any], str]:
    """A nested object and its path."""
    path = f"{where}.{key}"
    return _obj(_field(obj, key, where), path), path


def _list(obj: Mapping[str, Any], key: str, where: str) -> list[Any]:
    return _as_list(_field(obj, key, where), f"{where}.{key}")


def _opt_str(obj: Mapping[str, Any], key: str, where: str) -> str | None:
    """The text as given; null and blank mean None."""
    value = _field(obj, key, where)
    if value is None:
        return None
    if not isinstance(value, str):
        raise _wrong_type(f"{where}.{key}", "a string")
    return value if value.strip() else None


def _str(obj: Mapping[str, Any], key: str, where: str) -> str:
    value = _opt_str(obj, key, where)
    if value is None:
        raise _wrong_type(f"{where}.{key}", "a non-empty string")
    return value


def _opt_bool(obj: Mapping[str, Any], key: str, where: str) -> bool | None:
    value = _field(obj, key, where)
    if value is None or isinstance(value, bool):
        return value
    raise _wrong_type(f"{where}.{key}", "true/false")


def _bool(obj: Mapping[str, Any], key: str, where: str) -> bool:
    value = _opt_bool(obj, key, where)
    if value is None:
        raise _wrong_type(f"{where}.{key}", "true/false")
    return value


def _opt_int(obj: Mapping[str, Any], key: str, where: str) -> int | None:
    value = _field(obj, key, where)
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise _wrong_type(f"{where}.{key}", "a whole number")


def _int(obj: Mapping[str, Any], key: str, where: str) -> int:
    value = _opt_int(obj, key, where)
    if value is None:
        raise _wrong_type(f"{where}.{key}", "a whole number")
    return value


def _opt_float(obj: Mapping[str, Any], key: str, where: str) -> float | None:
    value = _field(obj, key, where)
    if value is None:
        return None
    if isinstance(value, float) and math.isfinite(value):  # json.loads accepts NaN, Infinity
        return value
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) < 10**9:
        return float(value)
    raise _wrong_type(f"{where}.{key}", "a number")


def _float(obj: Mapping[str, Any], key: str, where: str) -> float:
    value = _opt_float(obj, key, where)
    if value is None:
        raise _wrong_type(f"{where}.{key}", "a number")
    return value


def _as_term(value: object, path: str) -> str:
    if not isinstance(value, str) or not _TERM.fullmatch(value):
        raise _wrong_type(path, "a term")
    return value


def _term(obj: Mapping[str, Any], key: str, where: str) -> str:
    return _as_term(_field(obj, key, where), f"{where}.{key}")


def _date(obj: Mapping[str, Any], key: str, where: str, *, time_allowed: bool = False) -> date:
    value = _str(obj, key, where)
    found: date | None = None
    try:
        if _DATE.fullmatch(value):
            found = date.fromisoformat(value)
        elif time_allowed and _LOCAL_TIME.fullmatch(value):
            found = datetime.fromisoformat(value).date()
    except ValueError:
        found = None  # raised below: Python's message quotes the value
    if found is None:
        raise _wrong_type(f"{where}.{key}", "a date (YYYY-MM-DD)")
    return found


def _opt_local_time(obj: Mapping[str, Any], key: str, where: str) -> datetime | None:
    """Vienna wall clock as UTC. A time that occurs twice (end of DST) means the first one."""
    value = _opt_str(obj, key, where)
    if value is None:
        return None
    found: datetime | None = None
    try:
        if _LOCAL_TIME.fullmatch(value):
            found = datetime.fromisoformat(value).replace(tzinfo=_VIENNA).astimezone(UTC)
    except (ValueError, OverflowError):
        found = None  # raised below: Python's message quotes the value
    if found is None:
        raise _wrong_type(f"{where}.{key}", "a local time (YYYY-MM-DDTHH:MM:SS)")
    return found


def _local_time(obj: Mapping[str, Any], key: str, where: str) -> datetime:
    value = _opt_local_time(obj, key, where)
    if value is None:
        raise _wrong_type(f"{where}.{key}", "a local time (YYYY-MM-DDTHH:MM:SS)")
    return value


def _plain(text: str) -> str:
    """Titles and names with single spaces."""
    return " ".join(text.split())

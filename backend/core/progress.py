"""Grade average and curriculum progress (unofficial, JKU Hub's own calculation). Pure functions.

Grades and courses may be connector items or database rows: anything with the needed attributes.
ECTS and grade values are floats outside and ``Decimal`` inside. The only rounding is that of the
finished average.

A grade belongs to a curriculum course if the normalised titles and the types are equal, where VO
and VL are the same type. There is no fuzzy matching: a positive grade without a counterpart is
reported as unmatched (its ECTS still count in the overall sum).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol

from backend.connectors.curriculum.parse import Curriculum, CurriculumCourse, CurriculumGroup

CourseStatus = Literal["done", "current", "open"]


class GradeLike(Protocol):
    """``GradeItem`` or the ``Grade`` row."""

    @property
    def source(self) -> str: ...
    @property
    def source_id(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def course_type(self) -> str | None: ...
    @property
    def numeric(self) -> bool: ...
    @property
    def positive(self) -> bool: ...
    @property
    def gpa_relevant(self) -> bool: ...
    @property
    def gpa_value(self) -> float | None: ...
    @property
    def ects(self) -> float: ...
    @property
    def graded_on(self) -> date: ...
    @property
    def lva_nr(self) -> str | None: ...
    @property
    def term(self) -> str | None: ...


class CourseLike(Protocol):
    """``CourseItem`` or the ``Course`` row."""

    @property
    def name(self) -> str: ...
    @property
    def course_type(self) -> str | None: ...
    @property
    def ects(self) -> float | None: ...
    @property
    def term(self) -> str | None: ...
    @property
    def lva_nrs(self) -> Sequence[str]: ...


# --- average ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Average:
    value: float | None  # two decimals; None if there are no ECTS to weigh with
    ects: float
    count: int


def average(grades: Iterable[GradeLike]) -> Average:
    """ECTS-weighted mean over the numeric grades the university counts (negative ones too)."""
    weighted = total = Decimal(0)
    count = 0
    for grade in grades:
        if grade.gpa_relevant and grade.numeric and grade.gpa_value is not None:
            ects = _decimal(grade.ects)
            weighted += ects * _decimal(grade.gpa_value)
            total += ects
            count += 1
    if not total:
        return Average(None, 0.0, count)
    value = (weighted / total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return Average(float(value), float(total), count)


# --- matching --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Match[G: GradeLike]:
    grade: G
    module: str  # title of the top-level module
    course: CurriculumCourse
    position: int  # of the course in the curriculum, counted over all modules in page order


@dataclass(frozen=True, slots=True)
class Matching[G: GradeLike]:
    """Every positive grade is in exactly one of the two; both keep the order of the input."""

    matches: tuple[Match[G], ...]
    unmatched: tuple[G, ...]

    def module_of(self, grade: GradeLike) -> str | None:
        key = (grade.source, grade.source_id)
        for match in self.matches:
            if (match.grade.source, match.grade.source_id) == key:
                return match.module
        return None


def match[G: GradeLike](grades: Iterable[G], curriculum: Curriculum | None) -> Matching[G]:
    """Match positive grades to courses, one to one.

    Of several courses with the same title and type, one with the same ECTS is preferred, then
    curriculum order. If several grades compete for a course, the newest one gets it. The result
    does not depend on the order of ``grades``.
    """
    positive = [grade for grade in grades if grade.positive]
    entries = _entries(curriculum)
    newest_first = sorted(
        range(len(positive)),
        key=lambda i: (
            -positive[i].graded_on.toordinal(),
            positive[i].source,
            positive[i].source_id,
        ),
    )
    found = _assign(
        [
            (_key(positive[i].title, positive[i].course_type), positive[i].ects)
            for i in newest_first
        ],
        [course for _, course in entries],
        free=set(range(len(entries))),
    )
    position_of = {newest_first[k]: position for k, position in found.items()}
    matches = []
    unmatched = []
    for i, grade in enumerate(positive):
        if (position := position_of.get(i)) is None:
            unmatched.append(grade)
        else:
            module, course = entries[position]
            matches.append(Match(grade, module.title, course, position))
    return Matching(tuple(matches), tuple(unmatched))


type _Key = tuple[str, str]  # normalised title, type

_ECTS_REMARK_RE = re.compile(r"\(\s*\d+(?:[.,]\d+)?\s*ECTS\s*\)", re.IGNORECASE)
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})


def _key(title: str, course_type: str | None) -> _Key | None:
    """``None`` if there is nothing to compare: such a title or type never matches."""
    normalised = _normalise(title)
    kind = (course_type or "").strip().upper()
    if not normalised or not kind:
        return None
    return normalised, "VL" if kind == "VO" else kind


def _normalise(title: str) -> str:
    """Case, umlauts, accents, punctuation, "(*)" and "(x ECTS)" make no difference.

    "+" and "#" stay, because "C", "C++" and "C#" are different courses.
    """
    text = _ECTS_REMARK_RE.sub(" ", unicodedata.normalize("NFKC", title))
    text = unicodedata.normalize("NFKD", text.casefold().translate(_UMLAUTS))
    kept = []
    for char in text:
        if char.isalnum() or char in "+#":
            kept.append(char)
        elif unicodedata.category(char) not in ("Mn", "Cf"):  # accents, soft hyphens
            kept.append(" ")
    return " ".join("".join(kept).split())


def _entries(curriculum: Curriculum | None) -> list[tuple[CurriculumGroup, CurriculumCourse]]:
    """All (module, course) pairs in page order."""
    modules = curriculum.modules if curriculum else ()
    return [(module, course) for module in modules for course in module.courses()]


def _assign(
    wanted: Sequence[tuple[_Key | None, float | None]],
    courses: Sequence[CurriculumCourse],
    free: set[int],
) -> dict[int, int]:
    """Index in ``wanted`` -> index in ``courses``, one to one and only using ``free`` courses.

    Equal ECTS go first for all, so that nobody takes the course that suits another one better.
    """
    free = set(free)
    candidates: dict[_Key, list[int]] = {}
    for position, course in enumerate(courses):
        if key := _key(course.title, course.course_type):
            candidates.setdefault(key, []).append(position)
    found: dict[int, int] = {}
    for equal_ects in (True, False):
        for i, (wanted_key, ects) in enumerate(wanted):
            if wanted_key is None or i in found:
                continue
            for position in candidates.get(wanted_key, ()):
                if position in free and (not equal_ects or ects == courses[position].ects):
                    found[i] = position
                    free.remove(position)
                    break
    return found


# --- progress --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CourseProgress:
    title: str
    course_type: str
    ects: float  # as in the curriculum
    status: CourseStatus
    course_key: str | None  # "<term>-<LVA number>" of the matched grade or current course


@dataclass(frozen=True, slots=True)
class ModuleProgress:
    name: str
    ects_required: float  # the smaller figure if the curriculum gives a range
    ects_done: float  # never more than required
    courses: tuple[CourseProgress, ...]


@dataclass(frozen=True, slots=True)
class Progress[G: GradeLike]:
    """``Progress`` of docs/api.md without ``steop`` and ``as_of``.

    ``ects_total`` and ``ects_required`` come from the curriculum's own figures, never from adding
    up courses: modules with a choice list many more than required.
    """

    programme: str | None
    version: str | None
    ects_total: float | None
    ects_done: float  # plain sum over all positive grades, matched or not
    unmatched: tuple[G, ...]
    modules: tuple[ModuleProgress, ...]


def progress[G: GradeLike](
    grades: Iterable[G], current_courses: Iterable[CourseLike], curriculum: Curriculum | None
) -> Progress[G]:
    positive = [grade for grade in grades if grade.positive]
    matching = match(positive, curriculum)
    ects_done = float(sum((_decimal(grade.ects) for grade in positive), Decimal(0)))
    if curriculum is None:
        return Progress(None, None, None, ects_done, matching.unmatched, ())

    courses = [course for _, course in _entries(curriculum)]
    grade_at: dict[int, GradeLike] = {m.position: m.grade for m in matching.matches}
    current_at = _current(current_courses, positive, courses, taken=set(grade_at))

    def course_progress(position: int) -> CourseProgress:
        course = courses[position]
        status: CourseStatus = "open"
        key = None
        if grade := grade_at.get(position):
            status, key = "done", _course_key(grade.term, grade.lva_nr)
        elif current := current_at.get(position):
            status, key = "current", _keys_of(current)[0]
        return CourseProgress(course.title, course.course_type, course.ects, status, key)

    modules = []
    start = 0
    for module in curriculum.modules:
        positions = range(start, start + sum(1 for _ in module.courses()))
        start = positions.stop
        earned = iter(
            [_decimal(grade_at[p].ects) if p in grade_at else Decimal(0) for p in positions]
        )
        modules.append(
            ModuleProgress(
                name=module.title,
                ects_required=module.ects_min,
                ects_done=min(float(_earned(module, earned)), module.ects_min),
                courses=tuple(course_progress(p) for p in positions),
            )
        )
    return Progress(
        programme=curriculum.programme,
        version=curriculum.term,
        ects_total=curriculum.ects_total,
        ects_done=ects_done,
        unmatched=matching.unmatched,
        modules=tuple(modules),
    )


def _earned(group: CurriculumGroup, ects: Iterator[Decimal]) -> Decimal:
    """ECTS done in a group. ``ects`` yields those of each course in page order.

    Each subgroup is capped too: a second course of a "choose one" group cannot stand in for a
    missing course elsewhere in the module.
    """
    total = Decimal(0)
    for child in group.children:
        total += next(ects) if isinstance(child, CurriculumCourse) else _earned(child, ects)
    return min(total, _decimal(group.ects_max))


def _current(
    current_courses: Iterable[CourseLike],
    positive: Iterable[GradeLike],
    courses: Sequence[CurriculumCourse],
    taken: set[int],
) -> dict[int, CourseLike]:
    """Curriculum position -> current course, for courses that are not done yet."""
    seen = {_course_key(grade.term, grade.lva_nr) for grade in positive}
    usable = []
    for course in current_courses:
        if _key(course.name, course.course_type) is None:
            continue  # e.g. Moodle courses, which have no type
        keys = _keys_of(course)
        if keys[0] is not None and not seen.isdisjoint(keys):
            continue  # already graded, or listed twice
        seen.update(keys)
        usable.append(course)
    found = _assign(
        [(_key(course.name, course.course_type), course.ects) for course in usable],
        courses,
        free=set(range(len(courses))) - taken,
    )
    return {position: usable[i] for i, position in found.items()}


def _keys_of(course: CourseLike) -> list[str | None]:
    """At least one entry."""
    return [_course_key(course.term, lva_nr) for lva_nr in course.lva_nrs] or [None]


def _course_key(term: str | None, lva_nr: str | None) -> str | None:
    return f"{term}-{lva_nr}" if term and lva_nr else None


def _decimal(value: float) -> Decimal:
    return Decimal(str(value))  # the shortest decimal form, so 0.1 is exactly 0.1

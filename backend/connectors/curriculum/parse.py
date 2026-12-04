"""Parser for the public curriculum pages of the Studienhandbuch (``/curr/<page id>``), no I/O.

The page has one overview table: name and ECTS per row, the nesting drawn with eight leading dots
per level. Top-level rows are the modules. Groups are bold; courses are not and start with their
type ("VL …"). A misread row would silently change the student's progress, so anything unexpected
raises ``SourceChanged``.

ECTS of a group may be a range or a choice ("0,00-13,50", "0,00/3,00-13,50"): such a group lists
more courses than anyone has to take. Only the smallest and the largest value are kept.

"(*)" in front of a title is kept as ``starred``; ``star_note`` is the page's own explanation.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from selectolax.lexbor import LexborHTMLParser, LexborNode

from backend.connectors.base import SourceChanged

COURSE_TYPES = frozenset(
    ("AG", "EX", "IK", "KO", "KS", "KV", "PJ", "PR", "PS", "RE", "SE", "UE", "VL", "VO")
)

_DOTS_PER_LEVEL = 8
_STAR = "(*)"
_HEADING_RE = re.compile(r"(.+?)(?: \(([^()]*[0-9][^()]*)\))?")
_VERSION_RE = re.compile(r"([0-9]+)_([0-9]{4}[WS])")
_PAGE_ID_RE = re.compile(r"(?:https://studienhandbuch\.jku\.at)?/([0-9]+)(?:\?.*)?")
_NAME_RE = re.compile(r"(?:(\.+) )?(?!\.\.)(.+)")
_COURSE_RE = re.compile(r"([A-Z]{2,3}) (.+)")  # new types are fine as long as the row is not bold
_NUMBER = r"[0-9]{1,3}(?:,[0-9]{1,2})?"
_ECTS_RE = re.compile(rf"{_NUMBER}(?:-{_NUMBER})?(?:/{_NUMBER}(?:-{_NUMBER})?)*")


@dataclass(frozen=True, slots=True)
class CurriculumCourse:
    course_type: str  # "VL", "UE", …
    title: str
    ects: float
    page_id: int | None  # https://studienhandbuch.jku.at/<page id>
    starred: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "course_type": self.course_type,
            "title": self.title,
            "ects": self.ects,
            "page_id": self.page_id,
            "starred": self.starred,
        }


@dataclass(frozen=True, slots=True)
class CurriculumGroup:
    """A module (top level) or a group inside one. ``ects_min == ects_max`` unless it is a range."""

    title: str
    ects_min: float
    ects_max: float
    page_id: int | None
    starred: bool = False
    children: tuple[CurriculumGroup | CurriculumCourse, ...] = ()

    def courses(self) -> Iterator[CurriculumCourse]:
        """All courses of this group and its subgroups, in page order."""
        for child in self.children:
            if isinstance(child, CurriculumCourse):
                yield child
            else:
                yield from child.courses()

    def to_json(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "ects_min": self.ects_min,
            "ects_max": self.ects_max,
            "page_id": self.page_id,
            "starred": self.starred,
            "children": [child.to_json() for child in self.children],
        }


@dataclass(frozen=True, slots=True)
class Curriculum:
    programme: str  # heading without the code, e.g. "Bachelorstudium Informatik"
    code: str | None  # the heading's "(…)" as given, e.g. "UK 033/521"
    term: str  # version, e.g. "2030W"
    page_id: int
    modules: tuple[CurriculumGroup, ...]
    star_note: str | None = None  # the page's explanation of "(*)", if there is exactly one

    @property
    def ects_total(self) -> float | None:
        """Sum of the modules. ``None`` if a module has a range, because then it is not fixed."""
        if any(m.ects_min != m.ects_max for m in self.modules):
            return None
        return float(sum((Decimal(str(m.ects_min)) for m in self.modules), Decimal(0)))

    def to_json(self) -> dict[str, Any]:
        return {
            "programme": self.programme,
            "code": self.code,
            "term": self.term,
            "page_id": self.page_id,
            "modules": [module.to_json() for module in self.modules],
            "star_note": self.star_note,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Curriculum:
        """Inverse of ``to_json``. ``ValueError`` if ``data`` was not written by it."""
        try:
            return cls(
                programme=_typed(data["programme"], str),
                code=_optional(data["code"], str),
                term=_typed(data["term"], str),
                page_id=_typed(data["page_id"], int),
                modules=tuple(_group_from_json(m) for m in _typed(data["modules"], list)),
                star_note=_optional(data["star_note"], str),
            )
        except (KeyError, TypeError) as exc:
            raise ValueError("stored curriculum has an unknown format") from exc


# --- page ------------------------------------------------------------------------------------


def parse_curriculum(html: str) -> Curriculum:
    """Parse a ``/curr/<page id>`` page."""
    tree = LexborHTMLParser(html)
    programme, code = _heading(tree)
    shown = [version for version in _versions(tree) if version.shown]
    if len(shown) != 1:
        raise SourceChanged("Curriculum page: the shown version is not marked in the selector.")
    modules, star_note = _modules(_overview_rows(tree))
    if not modules:
        raise SourceChanged("Curriculum page: no module found.")
    return Curriculum(programme, code, shown[0].term, shown[0].page_id, modules, star_note)


def version_page_id(html: str, term: str) -> int | None:
    """Page id of the version from ``term`` ("2030W"), or ``None`` if the page does not list it."""
    ids = {v.page_id for v in _versions(LexborHTMLParser(html)) if v.term == term}
    if len(ids) > 1:
        raise SourceChanged("Curriculum page: the version selector lists a term more than once.")
    return ids.pop() if ids else None


@dataclass(frozen=True, slots=True)
class _Version:
    page_id: int
    term: str
    shown: bool


def _heading(tree: LexborHTMLParser) -> tuple[str, str | None]:
    headings = [_clean(node.text()) for node in tree.css("div.contentcell h3")]
    match = _HEADING_RE.fullmatch(headings[0]) if len(headings) == 1 else None
    if match is None:
        raise SourceChanged("Curriculum page: the programme heading is missing.")
    return match[1], match[2]


def _versions(tree: LexborHTMLParser) -> list[_Version]:
    versions = []
    for option in tree.css('select[name="id"] option'):
        match = _VERSION_RE.fullmatch(option.attributes.get("value") or "")
        if match is None:
            raise SourceChanged("Curriculum page: unknown entry in the version selector.")
        versions.append(_Version(int(match[1]), match[2], "selected" in option.attributes))
    if not versions:
        raise SourceChanged("Curriculum page: the version selector is missing.")
    return versions


def _overview_rows(tree: LexborHTMLParser) -> list[LexborNode]:
    """The rows below the header "Übersicht | ECTS Credits"."""
    headers = [th.parent for th in tree.css("th") if _clean(th.text()).startswith("ECTS")]
    header = headers[0] if len(headers) == 1 else None
    if header is None or header.parent is None or len(list(header.iter())) != 2:
        raise SourceChanged("Curriculum page: the overview table is missing.")
    return [row for row in header.parent.iter() if row.mem_id != header.mem_id]


# --- overview table --------------------------------------------------------------------------


def _modules(rows: list[LexborNode]) -> tuple[tuple[CurriculumGroup, ...], str | None]:
    modules: list[CurriculumGroup] = []
    # The groups whose rows are still being read, outermost first, with their children so far.
    path: list[tuple[CurriculumGroup, list[CurriculumGroup | CurriculumCourse]]] = []
    notes: set[str] = set()

    def close_down_to(level: int) -> None:
        while len(path) > level:
            group, children = path.pop()
            closed = replace(group, children=tuple(children))
            if path:
                path[-1][1].append(closed)
            else:
                modules.append(closed)

    for number, row in enumerate(rows, start=1):
        where = f"Curriculum page: row {number} of the overview"
        level, entry = _row(row, where)
        notes.update(_star_notes(row))
        close_down_to(level)
        if level > len(path):
            raise SourceChanged(f"{where} has no parent.")
        if isinstance(entry, CurriculumGroup):
            path.append((entry, []))
        elif path:
            path[-1][1].append(entry)
        else:
            raise SourceChanged(f"{where} is a course outside of any module.")
    close_down_to(0)
    return tuple(modules), notes.pop() if len(notes) == 1 else None


def _row(row: LexborNode, where: str) -> tuple[int, CurriculumGroup | CurriculumCourse]:
    cells = list(row.iter())
    if [cell.tag for cell in cells] != ["td", "td"]:
        raise SourceChanged(f"{where} does not have the two cells name and ECTS.")
    name_cell, ects_cell = cells

    name = _NAME_RE.fullmatch(_clean(name_cell.text()))
    if name is None:
        raise SourceChanged(f"{where} has no name.")
    level, rest = divmod(len(name[1] or ""), _DOTS_PER_LEVEL)
    if rest:
        raise SourceChanged(f"{where} has an unknown indentation.")
    starred = _STAR in name[2]
    title = _clean(name[2].replace(_STAR, " "))
    if not title:
        raise SourceChanged(f"{where} has no name.")
    page_id = _page_id(name_cell)
    ects_min, ects_max = _ects(_clean(ects_cell.text()), where)

    course = _COURSE_RE.fullmatch(title)
    if name_cell.css_first("b") is not None:
        if course and course[1] in COURSE_TYPES:
            raise SourceChanged(f"{where} is marked as a group but named like a course.")
        return level, CurriculumGroup(title, ects_min, ects_max, page_id, starred)
    if course is None:
        raise SourceChanged(f"{where} is neither marked as a group nor named like a course.")
    if ects_min != ects_max:
        raise SourceChanged(f"{where} is a course without fixed ECTS.")
    return level, CurriculumCourse(course[1], course[2], ects_min, page_id, starred)


def _ects(text: str, where: str) -> tuple[float, float]:
    """Smallest and largest value of "3,00", "0,00-13,50" or "0,00/3,00-13,50"."""
    if not _ECTS_RE.fullmatch(text):
        raise SourceChanged(f"{where} has unreadable ECTS.")
    values = [float(value.replace(",", ".")) for value in re.split("[-/]", text)]
    if values != sorted(values):
        raise SourceChanged(f"{where} has ECTS values in an unexpected order.")
    return values[0], values[-1]


def _page_id(cell: LexborNode) -> int | None:
    link = cell.css_first("a")
    match = _PAGE_ID_RE.fullmatch((link.attributes.get("href") or "") if link else "")
    return int(match[1]) if match else None


def _star_notes(row: LexborNode) -> Iterator[str]:
    for abbr in row.css("abbr"):
        if _clean(abbr.text()) == _STAR and (note := _clean(abbr.attributes.get("title") or "")):
            yield note


def _clean(text: str) -> str:
    return " ".join(text.split())


# --- JSON ------------------------------------------------------------------------------------


def _typed[T](value: Any, expected: type[T]) -> T:
    if type(value) is not expected:
        raise TypeError(f"expected {expected.__name__}")
    return value


def _optional[T](value: Any, expected: type[T]) -> T | None:
    return None if value is None else _typed(value, expected)


def _number(value: Any) -> float:
    return float(value) if type(value) is int else _typed(value, float)


def _group_from_json(data: Mapping[str, Any]) -> CurriculumGroup:
    return CurriculumGroup(
        title=_typed(data["title"], str),
        ects_min=_number(data["ects_min"]),
        ects_max=_number(data["ects_max"]),
        page_id=_optional(data["page_id"], int),
        starred=_typed(data["starred"], bool),
        children=tuple(
            _course_from_json(child) if "course_type" in child else _group_from_json(child)
            for child in _typed(data["children"], list)
        ),
    )


def _course_from_json(data: Mapping[str, Any]) -> CurriculumCourse:
    return CurriculumCourse(
        course_type=_typed(data["course_type"], str),
        title=_typed(data["title"], str),
        ects=_number(data["ects"]),
        page_id=_optional(data["page_id"], int),
        starred=_typed(data["starred"], bool),
    )

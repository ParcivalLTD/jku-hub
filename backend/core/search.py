"""Local full-text search (SQLite FTS5) over everything in the database.

The index is rebuilt after every sync: it is small, and a rebuild can never go stale.
User input is never passed to FTS as query syntax: every word becomes a quoted prefix term.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlmodel import Session, col, select

from backend.core.models import Activity, Course, CourseEvent, Deadline, Exam, Grade

MAX_HITS = 50
_CREATE = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5("
    "title, subtitle, kind UNINDEXED, ref_id UNINDEXED, term UNINDEXED, lva_nr, url UNINDEXED, "
    'tokenize = "unicode61 remove_diacritics 2")'
)
_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    kind: str
    id: int
    title: str
    subtitle: str
    term: str | None
    lva_nr: str | None
    url: str | None


def _rows(s: Session) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(kind: str, ref: int | None, title: str, parts: list[str | None], **kw: Any) -> None:
        subtitle = " · ".join(p for p in parts if p)
        row = {"kind": kind, "ref_id": ref, "title": title, "subtitle": subtitle}
        rows.append({**row, "term": None, "lva_nr": None, "url": None, **kw})

    courses = s.exec(select(Course).where(col(Course.removed_at).is_(None))).all()
    for c in courses:
        nr = c.lva_nrs[0] if c.lva_nrs else None
        parts = [c.course_type, nr, c.term, ", ".join(c.lecturers or [])]
        add("course", c.id, c.name, parts, term=c.term, lva_nr=nr, url=c.url)
    seen: set[tuple[str | None, str | None, str]] = set()
    events = s.exec(select(CourseEvent).where(col(CourseEvent.removed_at).is_(None))).all()
    for e in events:
        key = (e.term, e.lva_nr, e.title)  # one hit per course, not one per week
        if key in seen:
            continue
        seen.add(key)
        parts = [e.course_type, e.lva_nr, e.term, e.lecturer]
        add("event", e.id, e.title, parts, term=e.term, lva_nr=e.lva_nr)
    for x in s.exec(select(Exam).where(col(Exam.removed_at).is_(None))).all():
        parts = [x.course_type, x.lva_nr, x.term, x.location]
        add("exam", x.id, x.title, parts, term=x.term, lva_nr=x.lva_nr)
    for g in s.exec(select(Grade).where(col(Grade.removed_at).is_(None))).all():
        add("grade", g.id, g.title, [g.course_type, g.lva_nr, g.term], term=g.term, lva_nr=g.lva_nr)
    deadlines = s.exec(
        select(Deadline).where(col(Deadline.removed_at).is_(None), Deadline.module != "meeting")
    ).all()
    for d in deadlines:
        nr = d.lva_nrs[0] if d.lva_nrs else None
        add("deadline", d.id, d.title, [d.course_name], term=d.term, lva_nr=nr, url=d.url)
    by_moodle = {c.moodle_course_id: c for c in courses if c.moodle_course_id is not None}
    for a in s.exec(select(Activity).where(col(Activity.removed_at).is_(None))).all():
        if a.module == "label":
            continue
        course = by_moodle.get(a.moodle_course_id)
        nr = course.lva_nrs[0] if course and course.lva_nrs else None
        parts = [course.name if course else None, a.section]
        term = course.term if course else None
        add("activity", a.id, a.name, parts, term=term, lva_nr=nr, url=a.url)
    return rows


def rebuild(s: Session) -> int:
    s.execute(text(_CREATE))
    s.execute(text("DELETE FROM search_index"))
    rows = _rows(s)
    if rows:
        s.execute(
            text(
                "INSERT INTO search_index (title, subtitle, kind, ref_id, term, lva_nr, url) "
                "VALUES (:title, :subtitle, :kind, :ref_id, :term, :lva_nr, :url)"
            ),
            rows,
        )
    return len(rows)


def fts_query(user_input: str) -> str | None:
    words = [w.replace("_", " ").strip() for w in _WORD.findall(user_input)[:8]]
    terms = [f'"{w}"*' for w in words if w]
    return " ".join(terms) if terms else None


def search(s: Session, user_input: str) -> list[Hit]:
    query = fts_query(user_input)
    if query is None or len(user_input.strip()) < 2:
        return []
    s.execute(text(_CREATE))
    found = s.execute(
        text(
            "SELECT kind, ref_id, title, subtitle, term, lva_nr, url FROM search_index "
            "WHERE search_index MATCH :q "
            "ORDER BY bm25(search_index, 10.0, 3.0), title LIMIT :n"
        ),
        {"q": query, "n": MAX_HITS},
    ).all()
    return [Hit(r[0], int(r[1]), r[2], r[3], r[4], r[5], r[6]) for r in found]

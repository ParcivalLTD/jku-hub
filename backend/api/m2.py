"""Milestone 2 endpoints: grades, exams, courses, news, search (contract: docs/api.md)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date, datetime
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from sqlmodel import Session, col, select

from backend.api.serialize import (
    COURSE_KEY,
    RECENT_CHANGE,
    VIENNA,
    change_json,
    course_key,
    deadline_json,
    deadline_keys,
    event_json,
    iso,
    known_keys,
    room_json,
)
from backend.connectors.curriculum.parse import Curriculum
from backend.core import progress as progress_math
from backend.core import search as search_index
from backend.core.db import get_state
from backend.core.models import (
    Activity,
    Change,
    Course,
    CourseEvent,
    Deadline,
    Exam,
    Grade,
    StoredFact,
    to_db,
)
from backend.core.terms import current_term, term_order

if TYPE_CHECKING:
    from backend.api.app import Runtime

TERM_LABELS = {
    "semester": "Semester",
    "courses": "Lehrveranstaltungszeit",
    "mainRegistration": "LVA-Anmeldung",
    "coursesAllocation": "LVA-Zuteilung",
    "admissions": "Zulassungsfrist",
    "normalPayment": "Einzahlungsfrist",
    "extendedSemester": "Nachfrist",
}
_STATUS = {
    "moved": "moved",
    "room_changed": "room_changed",
    "added": "new",
    "restored": "new",
}


def as_of(s: Session, kind: str, source: str = "myjku") -> str | None:
    """When this kind of data was last completely refreshed (not when its source last ran)."""
    value = get_state(s, f"as_of:{kind}:{source}")
    return datetime.fromisoformat(value).astimezone(VIENNA).isoformat() if value else None


def latest_changes(
    s: Session, item_type: str, ids: Sequence[int | None], now: datetime
) -> dict[int, Change]:
    rows = s.exec(
        select(Change)
        .where(
            Change.item_type == item_type,
            col(Change.item_id).in_(ids),
            Change.detected_at >= to_db(now - RECENT_CHANGE),
        )
        .order_by(col(Change.id))
    ).all()
    return {c.item_id: c for c in rows}


def grade_json(g: Grade, module: str | None = None) -> dict[str, Any]:
    return {
        "id": g.id,
        "title": g.title,
        "course_type": g.course_type,
        "lva_nr": g.lva_nr,
        "term": g.term,
        "course_key": course_key(g.term, g.lva_nr),
        "grade": g.grade,
        "grade_short": g.grade_short,
        "numeric": g.numeric,
        "positive": g.positive,
        "counts_for_average": g.gpa_relevant and g.numeric and g.gpa_value is not None,
        "ects": g.ects,
        "graded_on": g.graded_on.isoformat(),
        "recognised": g.recognised,
        "module": module,
        "first_seen_at": iso(g.first_seen_at),
    }


def exam_json(x: Exam, change: Change | None) -> dict[str, Any]:
    status = "scheduled"
    if x.removed_at is not None:
        status = "cancelled"
    elif change is not None:
        status = _STATUS.get(change.kind, "scheduled")
    # Only "SIGNON" and "no value" have been seen; anything else is openly unknown.
    known = {None: False, "SIGNON": True}
    return {
        "id": x.id,
        "title": x.title,
        "lva_nr": x.lva_nr,
        "term": x.term,
        "course_key": course_key(x.term, x.lva_nr),
        "course_type": x.course_type,
        "start": iso(x.start),
        "end": iso(x.end),
        "location": x.location,
        "room": room_json(x.location),
        "mode": x.mode,
        "registered": known.get(x.registration_state),
        "registration_state": x.registration_state,
        "registration_begin": iso(x.registration_begin),
        "registration_end": iso(x.registration_end),
        "unregister_deadline": iso(x.unregister_deadline),
        "registrations": x.registrations,
        "max_registrations": x.max_registrations,
        "status": status,
        "change": change_json(change) if change else None,
    }


class CourseView:
    """Everything JKU Hub knows about the courses, merged by (term, LVA number)."""

    def __init__(self, s: Session, now: datetime) -> None:
        self.s = s
        self.now = now
        self.myjku: dict[str, Course] = {}
        self.moodle: dict[str, list[Course]] = defaultdict(list)
        for c in s.exec(select(Course).where(col(Course.removed_at).is_(None))).all():
            for nr in c.lva_nrs or []:
                key = course_key(c.term, nr)
                if key and c.source == "myjku":
                    self.myjku[key] = c
                elif key:
                    self.moodle[key].append(c)
        self.events: dict[str, list[CourseEvent]] = defaultdict(list)
        for e in s.exec(select(CourseEvent).order_by(col(CourseEvent.start))).all():
            if key := course_key(e.term, e.lva_nr):
                self.events[key].append(e)
        self.grades: dict[str, list[Grade]] = defaultdict(list)
        for g in s.exec(select(Grade).where(col(Grade.removed_at).is_(None))).all():
            if key := course_key(g.term, g.lva_nr):
                self.grades[key].append(g)
        # Moodle courses cover whole groups of LVA numbers; only the owner's own ones are courses.
        self.keys = known_keys(s)
        self.deadlines: dict[str, list[Deadline]] = defaultdict(list)
        for d in s.exec(
            select(Deadline)
            .where(col(Deadline.removed_at).is_(None), Deadline.module != "meeting")
            .order_by(col(Deadline.due))
        ).all():
            for key in deadline_keys(d):
                if key in self.keys:
                    self.deadlines[key].append(d)

    def title(self, key: str) -> str:
        if key in self.myjku:
            return self.myjku[key].name
        if self.events[key]:
            return self.events[key][0].title
        if self.grades[key]:
            return self.grades[key][0].title
        term, _, nr = key.partition("-")
        exam = self.s.exec(select(Exam).where(Exam.term == term, Exam.lva_nr == nr)).first()
        return exam.title if exam else key

    def events_json(self, events: list[CourseEvent]) -> list[dict[str, Any]]:
        changes = latest_changes(self.s, "event", [e.id for e in events], self.now)
        return [event_json(e, changes.get(e.id or 0)) for e in events]

    def open_deadlines(self, key: str) -> list[Deadline]:
        return [
            d
            for d in self.deadlines[key]
            if not d.done
            and not d.hidden
            and d.moodle_open is not False
            and d.due >= to_db(self.now)
        ]

    def summary(self, key: str) -> dict[str, Any]:
        term, _, nr = key.partition("-")
        mine, events, grades = self.myjku.get(key), self.events[key], self.grades[key]
        upcoming = [e for e in events if e.removed_at is None and e.start > to_db(self.now)]
        lecturers = list(mine.lecturers or []) if mine else []
        if not lecturers and events and events[0].lecturer:
            lecturers = [events[0].lecturer]
        course_type = mine.course_type if mine else None
        if course_type is None and events:
            course_type = events[0].course_type
        ects = mine.ects if mine else None
        if ects is None and grades:
            ects = grades[0].ects
        return {
            "key": key,
            "term": term,
            "lva_nr": nr,
            "title": self.title(key),
            "course_type": course_type or (grades[0].course_type if grades else None),
            "ects": ects,
            "lecturers": lecturers,
            "moodle_url": next((c.url for c in self.moodle[key] if c.url), None),
            "next_event": self.events_json(upcoming[:1])[0] if upcoming else None,
            "open_deadlines": len(self.open_deadlines(key)),
            "grade": grades[0].grade if grades else None,
        }

    def sections(self, key: str) -> list[dict[str, Any]]:
        ids = [c.moodle_course_id for c in self.moodle[key] if c.moodle_course_id is not None]
        rows = self.s.exec(
            select(Activity)
            .where(col(Activity.moodle_course_id).in_(ids), col(Activity.removed_at).is_(None))
            .order_by(col(Activity.moodle_course_id), col(Activity.position))
        ).all()
        # "New" for a week, however often the app is opened.
        added = {
            c.item_id
            for c in self.s.exec(
                select(Change).where(
                    Change.item_type == "activity",
                    Change.kind == "added",
                    Change.detected_at > to_db(self.now - RECENT_CHANGE),
                )
            ).all()
        }
        out: list[dict[str, Any]] = []
        for a in rows:
            if not out or out[-1]["_key"] != (a.moodle_course_id, a.section):
                key_ = (a.moodle_course_id, a.section)
                out.append({"_key": key_, "title": a.section, "activities": []})
            if a.module != "label":
                out[-1]["activities"].append(
                    {
                        "id": a.id,
                        "name": a.name,
                        "module": a.module,
                        "url": a.url,
                        "first_seen_at": iso(a.first_seen_at),
                        "is_new": a.id in added,
                    }
                )
        return [
            {"title": x["title"], "activities": x["activities"]} for x in out if x["activities"]
        ]


def term_dates(value: Any, today: date) -> list[dict[str, Any]]:
    """Stored myJKU term periods that are running or still to come."""
    out = []
    for dates in value or []:
        for p in dates["periods"]:
            if p["kind"] in TERM_LABELS and date.fromisoformat(p["end"]) >= today:
                out.append({"term": dates["term"], "label": TERM_LABELS[p["kind"]], **p})
    return sorted(out, key=lambda x: (x["start"], x["term"], x["kind"]))


def register(app: FastAPI, rt: Runtime, auth: list[Any]) -> None:
    def today() -> date:
        return rt.now().astimezone(VIENNA).date()

    def live_grades(s: Session) -> list[Grade]:
        query = select(Grade).where(col(Grade.removed_at).is_(None))
        return list(s.exec(query.order_by(col(Grade.graded_on).desc(), col(Grade.id).desc())).all())

    def curriculum_of(s: Session) -> Curriculum | None:
        stored = s.get(StoredFact, "curriculum")
        return Curriculum.from_json(stored.value) if stored else None

    @app.get("/api/grades", dependencies=auth)
    def grades() -> dict[str, Any]:
        with Session(rt.engine) as s:
            rows = live_grades(s)
            matching = progress_math.match(rows, curriculum_of(s))
            by_term: dict[str, list[Grade]] = defaultdict(list)
            for g in rows:
                if g.term:
                    by_term[g.term].append(g)
            return {
                "grades": [grade_json(g, matching.module_of(g)) for g in rows],
                "average": asdict(progress_math.average(rows)),
                "average_by_term": [
                    {"term": t, "average": asdict(progress_math.average(by_term[t]))}
                    for t in sorted(by_term, key=term_order, reverse=True)
                ],
                "as_of": as_of(s, "grade"),
            }

    @app.get("/api/progress", dependencies=auth)
    def progress() -> dict[str, Any]:
        with Session(rt.engine) as s:
            term = s.get(StoredFact, "myjku:term")
            current: Sequence[Course] = []
            if term is not None:
                current = s.exec(
                    select(Course).where(
                        Course.source == "myjku",
                        Course.term == term.value["term"],
                        col(Course.removed_at).is_(None),
                    )
                ).all()
            known = CourseView(s, rt.now()).keys
            found = progress_math.progress(live_grades(s), current, curriculum_of(s))
            modules = [asdict(m) for m in found.modules]
            for module in modules:
                for c in module["courses"]:
                    if c["course_key"] not in known:
                        c["course_key"] = None
            steop = s.get(StoredFact, "myjku:steop")
            return {
                "programme": found.programme,
                "version": found.version,
                "ects_total": found.ects_total,
                "ects_done": found.ects_done,
                "unmatched": [grade_json(g) for g in found.unmatched],
                "modules": modules,
                "steop": {
                    "state": steop.value["state"],
                    "done": steop.value["done_ects"],
                    "required": steop.value["required_ects"],
                }
                if steop
                else None,
                "as_of": as_of(s, "grade"),
            }

    @app.get("/api/exams", dependencies=auth)
    def exams(past: bool = False) -> dict[str, Any]:
        now = rt.now()
        with Session(rt.engine) as s:
            rows = s.exec(select(Exam).order_by(col(Exam.start))).all()
            if not past:
                rows = [x for x in rows if (x.end or x.start) > to_db(now)]
            changes = latest_changes(s, "exam", [x.id for x in rows], now)
            terms = s.get(StoredFact, "myjku:terms")
            return {
                "exams": [exam_json(x, changes.get(x.id or 0)) for x in rows],
                "term_dates": term_dates(terms.value if terms else None, today()),
                "as_of": as_of(s, "exam"),
            }

    @app.get("/api/courses", dependencies=auth)
    def courses(
        term: Annotated[str | None, Query(pattern=r"^\d{4}[WS]$")] = None,
    ) -> dict[str, Any]:
        with Session(rt.engine) as s:
            view = CourseView(s, rt.now())
            terms = sorted({k[:5] for k in view.keys}, key=term_order, reverse=True)
            chosen = term or current_term(today())
            if term is None and chosen not in terms:
                chosen = terms[0] if terms else chosen
            found = [view.summary(k) for k in sorted(view.keys) if k.startswith(f"{chosen}-")]
            return {
                "terms": terms,
                "term": chosen if terms else None,
                "courses": sorted(found, key=lambda c: (c["title"].casefold(), c["key"])),
            }

    @app.get("/api/courses/{key}", dependencies=auth)
    def course(key: str) -> dict[str, Any]:
        if not COURSE_KEY.fullmatch(key):
            raise HTTPException(404, "no such course")
        now = rt.now()
        with Session(rt.engine) as s:
            view = CourseView(s, now)
            if key not in view.keys:
                raise HTTPException(404, "no such course")
            mine = view.myjku.get(key)
            term, _, nr = key.partition("-")
            rows = s.exec(
                select(Exam).where(Exam.term == term, Exam.lva_nr == nr).order_by(col(Exam.start))
            ).all()
            changes = latest_changes(s, "exam", [x.id for x in rows], now)
            return {
                **view.summary(key),
                "hours_per_week": mine.hours_per_week if mine else None,
                "events": view.events_json(view.events[key]),
                "exams": [exam_json(x, changes.get(x.id or 0)) for x in rows],
                "deadlines": [deadline_json(d, now, {key}) for d in view.deadlines[key]],
                "grades": [grade_json(g) for g in view.grades[key]],
                "sections": view.sections(key),
                "content_as_of": as_of(s, "activity", "moodle-content"),
            }

    @app.get("/api/news", dependencies=auth)
    def news(
        before: Annotated[int | None, Query(ge=1)] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> dict[str, Any]:
        with Session(rt.engine) as s:
            query = select(Change).order_by(col(Change.id).desc()).limit(limit + 1)
            if before is not None:
                query = query.where(col(Change.id) < before)
            rows = list(s.exec(query).all())
            more, rows = len(rows) > limit, rows[:limit]
            keys = CourseView(s, rt.now()).keys
            out = []
            for c in rows:
                key, url = _origin(s, c, keys)
                out.append(
                    {**change_json(c), "course_key": key if key in keys else None, "url": url}
                )
            visit = get_state(s, "last_visit_at")
            return {
                "changes": out,
                "next_before": rows[-1].id if more else None,
                "last_visit_at": datetime.fromisoformat(visit).astimezone(VIENNA).isoformat()
                if visit
                else None,
            }

    @app.get("/api/search", dependencies=auth)
    def search(q: Annotated[str, Query(max_length=200)] = "") -> list[dict[str, Any]]:
        with Session(rt.engine) as s:
            hits = search_index.search(s, q)
            keys = CourseView(s, rt.now()).keys if hits else set()
        out = []
        for h in hits:
            key = course_key(h.term, h.lva_nr)
            out.append(
                {
                    "kind": h.kind,
                    "id": h.id,
                    "title": h.title,
                    "subtitle": h.subtitle,
                    "course_key": key if key in keys else None,
                    "url": h.url,
                }
            )
        return out


def _origin(s: Session, c: Change, known: set[str]) -> tuple[str | None, str | None]:
    """Course and link behind a change."""
    if c.item_type == "event" and (e := s.get(CourseEvent, c.item_id)):
        return course_key(e.term, e.lva_nr), None
    if c.item_type == "exam" and (x := s.get(Exam, c.item_id)):
        return course_key(x.term, x.lva_nr), None
    if c.item_type == "grade" and (g := s.get(Grade, c.item_id)):
        return course_key(g.term, g.lva_nr), None
    if c.item_type == "deadline" and (d := s.get(Deadline, c.item_id)):
        keys = deadline_keys(d)
        return next((k for k in keys if k in known), None), d.url
    if c.item_type == "activity" and (a := s.get(Activity, c.item_id)):
        course = s.exec(select(Course).where(Course.moodle_course_id == a.moodle_course_id)).first()
        own = (course_key(course.term, nr) for nr in course.lva_nrs or []) if course else ()
        return next((k for k in own if k and k in known), None), a.url
    return None, None

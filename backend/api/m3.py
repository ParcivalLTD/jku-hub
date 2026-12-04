"""Milestone 3 endpoints: Mensa, rooms, planner, study timer (contract: docs/api.md).

The plan and the study times are local. The only request this module can cause is one GET of a
public Studienhandbuch page of the owner's own curriculum, stored for 90 days.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from backend.api.m2 import CourseView
from backend.api.serialize import VIENNA, iso, known_keys, room_json
from backend.connectors.base import ConnectorError
from backend.connectors.curriculum.course_page import parse_course_page
from backend.connectors.curriculum.parse import Curriculum, CurriculumCourse
from backend.core import progress as progress_math
from backend.core.models import (
    Course,
    CoursePage,
    Grade,
    PlanItem,
    StoredFact,
    StudySession,
    from_db,
    to_db,
)
from backend.core.rooms import BUILDINGS, LECTURE_HALLS, parse_room
from backend.core.terms import current_term, next_term, term_order

if TYPE_CHECKING:
    from backend.api.app import Runtime

TERMS_AHEAD = 8
PAGE_MAX_AGE = timedelta(days=90)
MAX_SESSION = timedelta(hours=12)
TERM_PATTERN = r"^\d{4}[WS]$"


class PlanBody(BaseModel):
    term: str = Field(pattern=TERM_PATTERN)
    title: str = Field(min_length=1, max_length=300)
    course_type: str | None = Field(default=None, max_length=10)


class MoveBody(BaseModel):
    term: str = Field(pattern=TERM_PATTERN)


class StartBody(BaseModel):
    course_key: str | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=200)


def plan_terms(today: date) -> list[str]:
    terms = [current_term(today)]
    while len(terms) < TERMS_AHEAD:
        terms.append(next_term(terms[-1]))
    return terms


class PlannerView:
    def __init__(self, s: Session, today: date) -> None:
        self.terms = plan_terms(today)
        stored = s.get(StoredFact, "curriculum")
        self.curriculum = Curriculum.from_json(stored.value) if stored else None
        grades = s.exec(select(Grade).where(col(Grade.removed_at).is_(None))).all()
        term = s.get(StoredFact, "myjku:term")
        current = []
        if term is not None:
            current = list(
                s.exec(
                    select(Course).where(
                        Course.source == "myjku",
                        Course.term == term.value["term"],
                        col(Course.removed_at).is_(None),
                    )
                ).all()
            )
        self.progress = progress_math.progress(grades, current, self.curriculum)
        self.known = known_keys(s)
        self.items = {(i.course_type, i.title): i for i in s.exec(select(PlanItem)).all()}

    def rows(self) -> list[tuple[int, CurriculumCourse, progress_math.CourseProgress]]:
        """Every curriculum course with its module index and status, in page order."""
        if self.curriculum is None:
            return []
        return [
            (n, course, status)
            for n, (module, done) in enumerate(
                zip(self.curriculum.modules, self.progress.modules, strict=True)
            )
            for course, status in zip(module.courses(), done.courses, strict=True)
        ]

    def plan_of(
        self, course: CurriculumCourse, status: progress_math.CourseProgress
    ) -> PlanItem | None:
        # A course that is done or running is no longer planned.
        if status.status != "open":
            return None
        return self.items.get((course.course_type, course.title))

    def to_json(self, today: date) -> dict[str, Any]:
        by_term = {t: 0.0 for t in self.terms}
        modules: list[dict[str, Any]] = [
            {
                "name": m.name,
                "ects_required": m.ects_required,
                "ects_done": m.ects_done,
                "ects_planned": 0.0,
                "courses": [],
            }
            for m in self.progress.modules
        ]
        counted: set[int] = set()
        for n, course, status in self.rows():
            item = self.plan_of(course, status)
            # The same course can be listed in two modules: shown as planned in both, counted once.
            if item is not None and item.id is not None and item.id not in counted:
                counted.add(item.id)
                modules[n]["ects_planned"] += course.ects
                by_term[item.term] = by_term.get(item.term, 0.0) + course.ects
            key = status.course_key
            modules[n]["courses"].append(
                {
                    "title": course.title,
                    "course_type": course.course_type,
                    "ects": course.ects,
                    "page_id": course.page_id,
                    "status": status.status,
                    "course_key": key if key in self.known else None,
                    "planned_term": item.term if item else None,
                    "plan_id": item.id if item else None,
                }
            )
        return {
            "programme": self.progress.programme,
            "version": self.progress.version,
            "current_term": current_term(today),
            "terms": self.terms,
            "modules": modules,
            "by_term": [{"term": t, "ects": by_term[t]} for t in sorted(by_term, key=term_order)],
        }


def session_minutes(x: StudySession, now: datetime) -> int:
    # A forgotten timer must not count a whole night.
    end = min(from_db(x.ended_at) if x.ended_at else now, from_db(x.started_at) + MAX_SESSION)
    return max(0, int((end - from_db(x.started_at)).total_seconds() // 60))


def register(app: FastAPI, rt: Runtime, auth: list[Any]) -> None:
    timer_lock = threading.Lock()
    page_lock = threading.Lock()

    def today() -> date:
        return rt.now().astimezone(VIENNA).date()

    # -- Mensa and rooms --------------------------------------------------------------------

    @app.get("/api/mensa", dependencies=auth)
    def mensa() -> dict[str, Any]:
        with Session(rt.engine) as s:
            fact = s.get(StoredFact, "mensa")
            return {
                "restaurants": fact.value if fact else [],
                "as_of": iso(fact.updated_at) if fact else None,
            }

    @app.get("/api/rooms", dependencies=auth)
    def rooms() -> dict[str, Any]:
        halls = []
        for number in sorted(LECTURE_HALLS):
            room = parse_room(f"HS {number}")
            halls.append(
                {
                    "name": f"HS {number}",
                    "code": room.code if room else None,
                    "building_name": room.building_name if room else None,
                    "map_url": room.map_url if room else None,
                }
            )
        buildings = []
        for prefix, building in sorted(BUILDINGS.items()):
            room = parse_room(f"{prefix} 001")
            buildings.append(
                {
                    "prefix": prefix,
                    "name": building.name,
                    "map_url": room.map_url if room else None,
                }
            )
        return {"halls": halls, "buildings": buildings}

    @app.get("/api/rooms/lookup", dependencies=auth)
    def lookup(q: Annotated[str, Query(max_length=60)]) -> dict[str, Any] | None:
        room = room_json(q.strip().upper())
        return room if room and room["building_name"] else None

    # -- planner ----------------------------------------------------------------------------

    @app.get("/api/planner", dependencies=auth)
    def planner() -> dict[str, Any]:
        with Session(rt.engine) as s:
            return PlannerView(s, today()).to_json(today())

    @app.post("/api/planner/items", status_code=201, dependencies=auth)
    def plan(body: PlanBody) -> dict[str, int]:
        with Session(rt.engine) as s:
            view = PlannerView(s, today())
            if body.term not in view.terms:
                raise HTTPException(422, "that term cannot be planned")
            found = [
                status
                for _, course, status in view.rows()
                if (course.course_type, course.title) == (body.course_type, body.title)
            ]
            if not found:
                raise HTTPException(404, "not a course of your curriculum")
            if all(status.status != "open" for status in found):
                raise HTTPException(409, "that course is already done or running")
            if (body.course_type, body.title) in view.items:
                raise HTTPException(409, "that course is already planned")
            item = PlanItem(title=body.title, course_type=body.course_type, term=body.term)
            s.add(item)
            s.commit()
            s.refresh(item)
            assert item.id is not None
            return {"id": item.id}

    def plan_item(s: Session, item_id: int) -> PlanItem:
        item = s.get(PlanItem, item_id)
        if item is None:
            raise HTTPException(404, "no such plan entry")
        return item

    @app.patch("/api/planner/items/{item_id}", status_code=204, dependencies=auth)
    def move(item_id: int, body: MoveBody) -> Response:
        if body.term not in plan_terms(today()):
            raise HTTPException(422, "that term cannot be planned")
        with Session(rt.engine) as s:
            item = plan_item(s, item_id)
            item.term = body.term
            s.add(item)
            s.commit()
        return Response(status_code=204)

    @app.delete("/api/planner/items/{item_id}", status_code=204, dependencies=auth)
    def unplan(item_id: int) -> Response:
        with Session(rt.engine) as s:
            s.delete(plan_item(s, item_id))
            s.commit()
        return Response(status_code=204)

    @app.get("/api/planner/courses/{page_id}", dependencies=auth)
    def course_info(page_id: int) -> dict[str, Any]:
        now = rt.now()
        with Session(rt.engine) as s:
            allowed = {c.page_id for _, c, _ in PlannerView(s, today()).rows()}
            if page_id not in allowed:
                raise HTTPException(404, "not a page of your curriculum")
        with page_lock:  # opening the same course twice sends one request
            with Session(rt.engine) as s:
                stored = s.get(CoursePage, page_id)
                if stored is not None and now - from_db(stored.fetched_at) < PAGE_MAX_AGE:
                    return _page_json(stored)
            try:
                with rt.public_client() as http:
                    response = http.get(
                        f"https://studienhandbuch.jku.at/{page_id}",
                        connector="curriculum",
                        endpoint="course",
                    )
                if response.status_code != 200:
                    raise HTTPException(503, f"Studienhandbuch: HTTP {response.status_code}")
                info = parse_course_page(response.text, page_id)
            except ConnectorError as exc:
                raise HTTPException(503, str(exc)) from exc
            with Session(rt.engine) as s:
                page = s.merge(
                    CoursePage(page_id=page_id, value=info.to_json(), fetched_at=to_db(now))
                )
                s.commit()
                s.refresh(page)
                return _page_json(page)

    # -- study timer ------------------------------------------------------------------------

    def session_json(x: StudySession, titles: dict[str, str]) -> dict[str, Any]:
        return {
            "id": x.id,
            "course_key": x.course_key,
            "course_title": titles.get(x.course_key or ""),
            "note": x.note,
            "started_at": iso(x.started_at),
            "ended_at": iso(x.ended_at),
            "minutes": session_minutes(x, rt.now()),
        }

    def course_titles(s: Session, rows: list[StudySession]) -> dict[str, str]:
        wanted = {x.course_key for x in rows if x.course_key}
        if not wanted:
            return {}
        view = CourseView(s, rt.now())
        return {key: view.title(key) for key in wanted if key in view.keys}

    def running(s: Session) -> StudySession | None:
        query = select(StudySession).where(col(StudySession.ended_at).is_(None))
        return s.exec(query.order_by(col(StudySession.id).desc())).first()

    @app.get("/api/timer", dependencies=auth)
    def timer() -> dict[str, Any]:
        now = rt.now()
        days = [today() - timedelta(days=n) for n in range(6, -1, -1)]
        with Session(rt.engine) as s:
            rows = list(
                s.exec(
                    select(StudySession)
                    .where(StudySession.started_at >= to_db(now - timedelta(days=31)))
                    .order_by(col(StudySession.started_at).desc(), col(StudySession.id).desc())
                ).all()
            )
            active = running(s)
            titles = course_titles(s, rows + ([active] if active else []))
            per_day: dict[date, int] = defaultdict(int)
            per_course: dict[str | None, int] = defaultdict(int)
            for x in rows:
                minutes = session_minutes(x, now)
                per_day[from_db(x.started_at).astimezone(VIENNA).date()] += minutes
                if from_db(x.started_at) >= now - timedelta(days=30):
                    per_course[x.course_key] += minutes
            return {
                "running": session_json(active, titles) if active else None,
                "today_minutes": per_day[today()],
                "week": [{"date": d.isoformat(), "minutes": per_day[d]} for d in days],
                "by_course": [
                    {"course_key": k, "title": titles.get(k or ""), "minutes": m}
                    for k, m in sorted(per_course.items(), key=lambda x: (-x[1], x[0] or ""))
                ],
                "sessions": [session_json(x, titles) for x in rows[:50]],
            }

    @app.post("/api/timer/start", status_code=201, dependencies=auth)
    def start(body: StartBody) -> dict[str, Any]:
        with timer_lock, Session(rt.engine) as s:
            if body.course_key is not None and body.course_key not in known_keys(s):
                raise HTTPException(404, "no such course")
            if running(s) is not None:
                raise HTTPException(409, "a study session is already running")
            note = (body.note or "").strip() or None
            x = StudySession(course_key=body.course_key, note=note, started_at=to_db(rt.now()))
            s.add(x)
            s.commit()
            s.refresh(x)
            return session_json(x, course_titles(s, [x]))

    @app.post("/api/timer/stop", dependencies=auth)
    def stop() -> dict[str, Any]:
        with timer_lock, Session(rt.engine) as s:
            x = running(s)
            if x is None:
                raise HTTPException(409, "no study session is running")
            x.ended_at = min(to_db(rt.now()), from_db(x.started_at) + MAX_SESSION)
            s.add(x)
            s.commit()
            s.refresh(x)
            return session_json(x, course_titles(s, [x]))

    @app.delete("/api/timer/sessions/{session_id}", status_code=204, dependencies=auth)
    def remove(session_id: int) -> Response:
        with timer_lock, Session(rt.engine) as s:
            x = s.get(StudySession, session_id)
            if x is None:
                raise HTTPException(404, "no such study session")
            s.delete(x)
            s.commit()
        return Response(status_code=204)


def _page_json(page: CoursePage) -> dict[str, Any]:
    return {
        **page.value,
        "page_id": page.page_id,
        "url": f"https://studienhandbuch.jku.at/{page.page_id}",
        "fetched_at": iso(page.fetched_at),
    }

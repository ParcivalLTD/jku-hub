"""Persist normalized items and record what changed.

Rules
-----
* An item is identified by ``(source, source_id)``.
* The first sync of a source is the *baseline*: items are stored without "added" changes.
* Events: new start/end → ``moved``; new location → ``room_changed``; missing from a complete
  snapshot → ``removed`` (cancelled, or taken out of KUSSS: the feed does not say which);
  back again → ``restored``.
* Only **future** items are ever marked removed. Past events leaving a feed is normal.
* A snapshot that would remove most of the known future items is not believed
  (``SuspiciousSnapshot``): better stale than wrongly "everything cancelled".
* Deadlines merge two views of the same Moodle event. The calendar export only fills gaps, and a
  deadline is removed only when neither view lists it any more.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlmodel import Session, col, select

from backend.connectors.base import (
    ActivityItem,
    CourseItem,
    DeadlineItem,
    EventItem,
    ExamItem,
    GradeItem,
    SnapshotScope,
    SourceChanged,
    SyncResult,
)
from backend.core.models import (
    Activity,
    AppState,
    Change,
    Course,
    CourseEvent,
    Deadline,
    Exam,
    Grade,
    StoredFact,
    from_db,
    to_db,
)

DEADLINE_SOURCE = "moodle"
ICAL_SOURCE = "moodle-ical"
_GRADE_FIELDS = (
    "title",
    "grade",
    "grade_short",
    "numeric",
    "positive",
    "gpa_relevant",
    "gpa_value",
    "ects",
    "graded_on",
    "course_type",
    "lva_nr",
    "term",
    "recognised",
)
_EXAM_TIMES = ("start", "end", "registration_begin", "registration_end", "unregister_deadline")
_EXAM_FIELDS = (
    "title",
    "lva_nr",
    "term",
    "course_type",
    "location",
    "mode",
    "registration_state",
    "registrations",
    "max_registrations",
    "past",
)
_ACTIVITY_FIELDS = ("moodle_course_id", "name", "module", "section", "position", "url")
_SILENT_MODULES = frozenset({"label"})  # text blocks between activities, not news
AJAX_SOURCE = "moodle-ajax"
MEETING = "meeting"  # not a deadline: stored, but never reported as a deadline change


class SuspiciousSnapshot(SourceChanged):
    pass


@dataclass
class DiffStats:
    items: int = 0
    added: int = 0
    changed: int = 0
    removed: int = 0
    seen_events: set[str] = field(default_factory=set)
    seen_deadlines: set[str] = field(default_factory=set)
    seen_courses: set[str] = field(default_factory=set)
    seen_grades: set[str] = field(default_factory=set)
    seen_exams: set[str] = field(default_factory=set)
    seen_activities: set[str] = field(default_factory=set)


def _hash(values: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()


def _iso(value: datetime) -> str:
    return from_db(value).isoformat()


class Differ:
    def __init__(
        self,
        session: Session,
        now: datetime,
        *,
        baseline: bool,
        accept_removals: bool = False,
    ) -> None:
        self.accept_removals = accept_removals
        self.s = session
        self.now = to_db(now)
        self.baseline = baseline
        self.stats = DiffStats()
        self._known_courses: dict[int, bool] = {}

    def apply(self, result: SyncResult) -> DiffStats:
        self._check_duplicates(result)
        for item in result.items:
            self.stats.items += 1
            if isinstance(item, EventItem):
                self._event(item)
            elif isinstance(item, DeadlineItem):
                self._deadline(item)
            elif isinstance(item, CourseItem):
                self._course(item)
            elif isinstance(item, GradeItem):
                self._grade(item)
            elif isinstance(item, ExamItem):
                self._exam(item)
            else:
                self._activity(item)
        for fact in result.facts:
            self.s.merge(StoredFact(key=fact.key, value=fact.value, updated_at=self.now))
        self.s.flush()
        for scope in result.snapshots:
            self._snapshot(scope)
            key = f"as_of:{scope.kind}:{scope.source}"
            self.s.merge(AppState(key=key, value=self.now.isoformat()))
        return self.stats

    @staticmethod
    def _check_duplicates(result: SyncResult) -> None:
        seen: set[tuple[type, str, str]] = set()
        for item in result.items:
            key = (type(item), item.source, item.source_id)
            if key in seen:
                raise SourceChanged(f"{item.source}: duplicate item id in one response")
            seen.add(key)

    def _change(
        self, kind: str, item_type: str, item_id: int | None, title: str, old: Any, new: Any
    ) -> None:
        assert item_id is not None
        self.s.add(
            Change(
                kind=kind,
                item_type=item_type,
                item_id=item_id,
                title=title,
                detected_at=self.now,
                old=old,
                new=new,
            )
        )

    # -- events -----------------------------------------------------------------------------

    def _event(self, item: EventItem) -> None:
        self.stats.seen_events.add(item.source_id)
        values: dict[str, Any] = {
            "uid": item.uid,
            "kind": item.kind,
            "title": item.title,
            "start": to_db(item.start),
            "end": to_db(item.end),
            "lva_nr": item.lva_nr,
            "term": item.term,
            "lecturer": item.lecturer,
            "course_type": item.course_type,
            "location": item.location,
            "description": item.description,
        }
        digest = _hash(values)
        row = self.s.exec(
            select(CourseEvent).where(
                CourseEvent.source == item.source, CourseEvent.source_id == item.source_id
            )
        ).first()
        if row is None:
            row = CourseEvent(
                source=item.source,
                source_id=item.source_id,
                first_seen_at=self.now,
                updated_at=self.now,
                content_hash=digest,
                **values,
            )
            self.s.add(row)
            self.s.flush()
            self.stats.added += 1
            if not self.baseline:
                new = {
                    "start": _iso(row.start),
                    "end": _iso(row.end),
                    "location": row.location,
                }
                self._change("added", "event", row.id, row.title, None, new)
            return
        if row.removed_at is not None:
            row.removed_at = None
            self._change(
                "restored", "event", row.id, item.title, None, {"start": _iso(values["start"])}
            )
            self.stats.changed += 1
        if row.content_hash == digest:
            self.s.add(row)
            return
        if (row.start, row.end) != (values["start"], values["end"]):
            self._change(
                "moved",
                "event",
                row.id,
                item.title,
                {"start": _iso(row.start), "end": _iso(row.end)},
                {"start": _iso(values["start"]), "end": _iso(values["end"])},
            )
        if row.location != item.location:
            self._change(
                "room_changed",
                "event",
                row.id,
                item.title,
                {"location": row.location},
                {"location": item.location},
            )
        for key, value in values.items():
            setattr(row, key, value)
        row.content_hash, row.updated_at = digest, self.now
        self.s.add(row)
        self.stats.changed += 1

    # -- deadlines --------------------------------------------------------------------------

    def _deadline(self, item: DeadlineItem) -> None:
        self.stats.seen_deadlines.add(item.source_id)
        from_ical = item.source == ICAL_SOURCE
        row = self.s.exec(
            select(Deadline).where(
                Deadline.source == DEADLINE_SOURCE, Deadline.source_id == item.source_id
            )
        ).first()
        is_new = row is None
        if row is None:
            row = Deadline(
                source=DEADLINE_SOURCE,
                source_id=item.source_id,
                first_seen_at=self.now,
                updated_at=self.now,
                content_hash="",
                title=item.title,
                due=to_db(item.due),
                module=item.module,
            )
        old_due = row.due
        if from_ical:
            row.in_ical = True
        else:
            row.moodle_open = True
            row.ends_at = to_db(item.end) if item.end else None
            row.title = item.title
            row.module = item.module
        # the export only fills gaps left by the richer AJAX data
        for key in ("course_name", "moodle_course_id", "term", "url"):
            value = getattr(item, key)
            if value is not None and (not from_ical or getattr(row, key) is None):
                setattr(row, key, value)
        if item.lva_nrs and (not from_ical or not row.lva_nrs):
            row.lva_nrs = list(item.lva_nrs)
        # The timeline knows personal extensions, the export does not: it never overrides.
        if is_new or not from_ical or row.moodle_open is None:
            row.due = to_db(item.due)
        digest = _hash({"title": row.title, "due": row.due, "module": row.module, "url": row.url})
        changed = digest != row.content_hash
        restored = row.removed_at is not None
        row.removed_at = None
        if changed:
            row.content_hash, row.updated_at = digest, self.now
        self.s.add(row)
        self.s.flush()
        if is_new:
            self.stats.added += 1
            if not self.baseline and row.module != MEETING:
                self._change("added", "deadline", row.id, row.title, None, {"due": _iso(row.due)})
            return
        if restored and row.module != MEETING:
            self._change("restored", "deadline", row.id, row.title, None, {"due": _iso(row.due)})
        if old_due != row.due and row.module != MEETING:
            self._change(
                "moved",
                "deadline",
                row.id,
                row.title,
                {"due": _iso(old_due)},
                {"due": _iso(row.due)},
            )
        if changed or restored:
            self.stats.changed += 1

    # -- courses ----------------------------------------------------------------------------

    def _course(self, item: CourseItem) -> None:
        self.stats.seen_courses.add(item.source_id)
        values: dict[str, Any] = {
            "name": item.name,
            "short_name": item.short_name,
            "lva_nrs": list(item.lva_nrs),
            "term": item.term,
            "url": item.url,
            "course_type": item.course_type,
            "ects": item.ects,
            "moodle_course_id": item.moodle_course_id,
            "progress": item.progress,
            "lecturers": list(item.lecturers),
            "hours_per_week": item.hours_per_week,
            "code": item.code,
        }
        digest = _hash(values)
        row = self.s.exec(
            select(Course).where(Course.source == item.source, Course.source_id == item.source_id)
        ).first()
        if row is None:
            self.s.add(
                Course(
                    source=item.source,
                    source_id=item.source_id,
                    first_seen_at=self.now,
                    updated_at=self.now,
                    content_hash=digest,
                    **values,
                )
            )
            self.stats.added += 1
        elif row.content_hash != digest or row.removed_at is not None:
            for key, value in values.items():
                setattr(row, key, value)
            row.content_hash, row.updated_at, row.removed_at = digest, self.now, None
            self.s.add(row)
            self.stats.changed += 1

    # -- grades -----------------------------------------------------------------------------

    def _grade(self, item: GradeItem) -> None:
        self.stats.seen_grades.add(item.source_id)
        values = {k: getattr(item, k) for k in _GRADE_FIELDS}
        digest = _hash(values)
        row = self.s.exec(
            select(Grade).where(Grade.source == item.source, Grade.source_id == item.source_id)
        ).first()
        if row is None:
            row = Grade(**self._tracking(item, digest), **values)
            self.s.add(row)
            self.s.flush()
            self.stats.added += 1
            if not self.baseline:
                self._change("added", "grade", row.id, row.title, None, {"grade": row.grade})
            return
        if row.removed_at is not None:
            row.removed_at = None
            self._change("restored", "grade", row.id, item.title, None, {"grade": item.grade})
        if row.content_hash == digest:
            self.s.add(row)
            return
        if row.grade != item.grade or row.ects != item.ects:
            self._change(
                "updated",
                "grade",
                row.id,
                item.title,
                {"grade": row.grade, "ects": row.ects},
                {"grade": item.grade, "ects": item.ects},
            )
        self._store(row, values, digest)

    def _grades_gone(self, source: str) -> None:
        rows = self.s.exec(
            select(Grade).where(Grade.source == source, col(Grade.removed_at).is_(None))
        ).all()
        gone = [r for r in rows if r.source_id not in self.stats.seen_grades]
        # Grades practically never vanish: even a few missing ones are not believed.
        if gone and not self.accept_removals and len(gone) > 1:
            raise SuspiciousSnapshot(
                f"{source}: {len(gone)} of {len(rows)} grades vanished; keeping the old data. "
                f"If this is right, run: jku-hub sync {source} --accept-removals"
            )
        for row in gone:
            row.removed_at = self.now
            self.s.add(row)
            self._change("removed", "grade", row.id, row.title, {"grade": row.grade}, None)
            self.stats.removed += 1

    # -- exams ------------------------------------------------------------------------------

    def _exam(self, item: ExamItem) -> None:
        self.stats.seen_exams.add(item.source_id)
        values: dict[str, Any] = {k: getattr(item, k) for k in _EXAM_FIELDS}
        for key in _EXAM_TIMES:
            value = getattr(item, key)
            values[key] = to_db(value) if value is not None else None
        digest = _hash(values)
        row = self.s.exec(
            select(Exam).where(Exam.source == item.source, Exam.source_id == item.source_id)
        ).first()
        if row is None:
            row = Exam(**self._tracking(item, digest), **values)
            self.s.add(row)
            self.s.flush()
            self.stats.added += 1
            if not self.baseline:
                new = {"start": _iso(row.start), "location": row.location}
                self._change("added", "exam", row.id, row.title, None, new)
            return
        if row.removed_at is not None:
            row.removed_at = None
            new = {"start": _iso(values["start"])}
            self._change("restored", "exam", row.id, item.title, None, new)
            self.stats.changed += 1
        if row.content_hash == digest:
            self.s.add(row)
            return
        if (row.start, row.end) != (values["start"], values["end"]):
            self._change(
                "moved",
                "exam",
                row.id,
                item.title,
                {"start": _iso(row.start), "end": _iso(row.end) if row.end else None},
                {
                    "start": _iso(values["start"]),
                    "end": _iso(values["end"]) if values["end"] else None,
                },
            )
        if row.location != item.location:
            old, new = {"location": row.location}, {"location": item.location}
            self._change("room_changed", "exam", row.id, item.title, old, new)
        if row.registration_state != item.registration_state:
            self._change(
                "updated",
                "exam",
                row.id,
                item.title,
                {"registration_state": row.registration_state},
                {"registration_state": item.registration_state},
            )
        self._store(row, values, digest)

    def _exams_gone(self, source: str, start: datetime) -> None:
        rows = self.s.exec(
            select(Exam).where(
                Exam.source == source, Exam.start >= start, col(Exam.removed_at).is_(None)
            )
        ).all()
        gone = [r for r in rows if r.source_id not in self.stats.seen_exams]
        self._believable(source, len(rows), len(gone))
        for row in gone:
            row.removed_at = self.now
            self.s.add(row)
            old = {"start": _iso(row.start), "location": row.location}
            self._change("removed", "exam", row.id, row.title, old, None)
            self.stats.removed += 1

    # -- Moodle activities ------------------------------------------------------------------

    def _activity(self, item: ActivityItem) -> None:
        self.stats.seen_activities.add(item.source_id)
        values = {k: getattr(item, k) for k in _ACTIVITY_FIELDS}
        digest = _hash(values)
        row = self.s.exec(
            select(Activity).where(
                Activity.source == item.source, Activity.source_id == item.source_id
            )
        ).first()
        if row is None:
            row = Activity(**self._tracking(item, digest), **values)
            self.s.add(row)
            self.s.flush()
            self.stats.added += 1
            if self._course_known(item.moodle_course_id) and item.module not in _SILENT_MODULES:
                new = {"module": row.module}
                self._change("added", "activity", row.id, row.name, None, new)
            return
        restored = row.removed_at is not None
        row.removed_at = None
        if restored and item.module not in _SILENT_MODULES:
            self._change("restored", "activity", row.id, item.name, None, {"module": item.module})
        if row.content_hash == digest and not restored:
            return
        self._store(row, values, digest)

    def _course_known(self, moodle_course_id: int) -> bool:
        """False during the first sync of a course: its existing content is not news."""
        if moodle_course_id not in self._known_courses:
            state = self.s.get(AppState, f"baseline:content:{moodle_course_id}")
            self._known_courses[moodle_course_id] = state is not None
        return self._known_courses[moodle_course_id]

    def _activities_gone(self, scope: SnapshotScope) -> None:
        course = scope.moodle_course_id
        if course is None:
            raise ValueError("activity snapshots need a moodle_course_id")
        rows = self.s.exec(
            select(Activity).where(
                Activity.source == scope.source,
                Activity.moodle_course_id == course,
                col(Activity.removed_at).is_(None),
            )
        ).all()
        gone = [r for r in rows if r.source_id not in self.stats.seen_activities]
        self._believable(scope.source, len(rows), len(gone))
        for row in gone:
            row.removed_at = self.now
            self.s.add(row)
            if row.module not in _SILENT_MODULES:
                self._change("removed", "activity", row.id, row.name, {"module": row.module}, None)
            self.stats.removed += 1
        self.s.merge(AppState(key=f"baseline:content:{course}", value=self.now.isoformat()))

    # -- helpers ----------------------------------------------------------------------------

    def _tracking(self, item: GradeItem | ExamItem | ActivityItem, digest: str) -> dict[str, Any]:
        return {
            "source": item.source,
            "source_id": item.source_id,
            "first_seen_at": self.now,
            "updated_at": self.now,
            "content_hash": digest,
        }

    def _store(self, row: Grade | Exam | Activity, values: dict[str, Any], digest: str) -> None:
        for key, value in values.items():
            setattr(row, key, value)
        row.content_hash, row.updated_at = digest, self.now
        self.s.add(row)
        self.stats.changed += 1

    # -- complete snapshots -----------------------------------------------------------------

    def _snapshot(self, scope: SnapshotScope) -> None:
        start = max(self.now, to_db(scope.window_start)) if scope.window_start else self.now
        end = to_db(scope.window_end) if scope.window_end else None
        if scope.kind == "event":
            self._events_gone(scope.source, start, end)
        elif scope.kind == "deadline":
            self._deadlines_gone(scope.source, start, end)
        elif scope.kind == "exam":
            self._exams_gone(scope.source, start)
        elif scope.kind == "grade":
            self._grades_gone(scope.source)
        elif scope.kind == "activity":
            self._activities_gone(scope)
        else:
            query = select(Course).where(
                Course.source == scope.source, col(Course.removed_at).is_(None)
            )
            if scope.term is not None:
                query = query.where(Course.term == scope.term)
            for course in self.s.exec(query).all():
                if course.source_id not in self.stats.seen_courses:
                    course.removed_at = self.now
                    self.s.add(course)
                    self.stats.removed += 1

    def _believable(self, source: str, known: int, gone: int) -> None:
        if not self.accept_removals and known >= 10 and gone > known / 2:
            raise SuspiciousSnapshot(
                f"{source}: {gone} of {known} upcoming entries vanished at once; "
                "keeping the old data. If this is right, run: "
                f"jku-hub sync {source} --accept-removals"
            )

    def _events_gone(self, source: str, start: datetime, end: datetime | None) -> None:
        query = select(CourseEvent).where(
            CourseEvent.source == source,
            CourseEvent.start >= start,
            col(CourseEvent.removed_at).is_(None),
        )
        if end is not None:
            query = query.where(CourseEvent.start < end)
        rows = self.s.exec(query).all()
        gone = [r for r in rows if r.source_id not in self.stats.seen_events]
        self._believable(source, len(rows), len(gone))
        for row in gone:
            row.removed_at = self.now
            self.s.add(row)
            old = {"start": _iso(row.start), "end": _iso(row.end), "location": row.location}
            self._change("removed", "event", row.id, row.title, old, None)
            self.stats.removed += 1

    def _deadlines_gone(self, source: str, start: datetime, end: datetime | None) -> None:
        query = select(Deadline).where(Deadline.due >= start, col(Deadline.removed_at).is_(None))
        if end is not None:
            query = query.where(Deadline.due < end)
        seen = self.stats.seen_deadlines
        listed = [
            r
            for r in self.s.exec(query).all()
            if (r.in_ical if source == ICAL_SOURCE else r.moodle_open)
        ]
        gone = [r for r in listed if r.source_id not in seen]
        if source == ICAL_SOURCE:
            # Submitting work shrinks the timeline legitimately, but never the calendar export.
            self._believable(source, len(listed), len(gone))
        for row in gone:
            if source == ICAL_SOURCE:
                row.in_ical = False
            else:
                row.moodle_open = False
            if not row.in_ical and row.moodle_open is not True:
                row.removed_at = self.now
                if row.module != MEETING:
                    self._change(
                        "removed", "deadline", row.id, row.title, {"due": _iso(row.due)}, None
                    )
                self.stats.removed += 1
            self.s.add(row)

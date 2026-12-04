"""Moodle: session AJAX (courses, timeline) and the tokenized calendar export (no session)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from backend.connectors import feeds
from backend.connectors.base import (
    ActivityItem,
    AuthRequired,
    SnapshotScope,
    SourceChanged,
    SyncContext,
    SyncResult,
)
from backend.connectors.moodle import parse
from backend.core.http import PoliteClient
from backend.core.terms import current_term

COURSES = "core_course_get_enrolled_courses_by_timeline_classification"
TIMELINE = "core_calendar_get_action_events_by_timesort"
STATE = "core_courseformat_get_state"
VIENNA = ZoneInfo("Europe/Vienna")
PAGE = 50
MAX_PAGES = 10
# "recent and next 60 days" is what the export preset covers; stay inside it.
EXPORT_WINDOW = timedelta(days=55)


class MoodleIcalConnector:
    label = "Moodle calendar export"
    needs_session = False
    interval_s = 30 * 60

    def __init__(self, name: str = "moodle-ical") -> None:
        self.name = name

    def sync(self, ctx: SyncContext) -> SyncResult:
        url = feeds.moodle_link(ctx.http)
        response = ctx.http.get(url, connector=self.name, endpoint="feed")
        if response.status_code != 200:
            raise SourceChanged(f"Moodle calendar export answered HTTP {response.status_code}")
        scope = SnapshotScope("deadline", self.name, ctx.now, ctx.now + EXPORT_WINDOW)
        return SyncResult(items=list(parse.parse_export_ics(response.text)), snapshots=[scope])


class _MoodleSession:
    """Login check, sesskey and AJAX calls shared by the session-based connectors."""

    name: str
    wwwroot: str

    def _sesskey(self, http: PoliteClient) -> str:
        response = http.get(f"{self.wwwroot}/my/", connector=self.name, endpoint="my")
        if not parse.is_logged_in(response.text):
            raise AuthRequired("the Moodle session has expired")
        sesskey = parse.extract_sesskey(response.text)
        if sesskey is None:
            raise SourceChanged("Moodle's dashboard no longer contains a sesskey")
        return sesskey

    def _call(self, ctx: SyncContext, sesskey: str, method: str, args: dict[str, Any]) -> Any:
        response = ctx.http.post(
            f"{self.wwwroot}/lib/ajax/service.php?sesskey={sesskey}&info={method}",
            connector=self.name,
            endpoint=method,
            json=parse.ajax_payload(method, args),
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceChanged(f"Moodle {method}: the answer is not JSON") from exc
        return parse.unwrap_ajax(payload)


class MoodleAjaxConnector(_MoodleSession):
    label = "Moodle courses and timeline"
    needs_session = True
    interval_s = 30 * 60

    def __init__(self, name: str = "moodle-ajax", wwwroot: str = "https://moodle.jku.at") -> None:
        self.name = name
        self.wwwroot = wwwroot.rstrip("/")

    def sync(self, ctx: SyncContext) -> SyncResult:
        sesskey = self._sesskey(ctx.http)
        result = SyncResult()
        self._courses(ctx, sesskey, result)
        self._timeline(ctx, sesskey, result)
        return result

    def _courses(self, ctx: SyncContext, sesskey: str, result: SyncResult) -> None:
        # limit 0 = everything in one answer. Paging is unreliable: on 2026-11-29 the first page
        # (limit 50) held all courses, yet later offsets returned some of them again.
        args = {"classification": "all", "limit": 0, "offset": 0, "sort": "fullname"}
        courses = parse.parse_courses(self._call(ctx, sesskey, COURSES, args))
        result.items.extend(courses)
        if courses:
            result.snapshots.append(SnapshotScope("course", "moodle-ajax"))
        else:
            result.warnings.append("Moodle returned no courses at all")

    def _timeline(self, ctx: SyncContext, sesskey: str, result: SyncResult) -> None:
        end = ctx.now + timedelta(days=180)
        args: dict[str, Any] = {
            "timesortfrom": int((ctx.now - timedelta(days=14)).timestamp()),
            "timesortto": int(end.timestamp()),
            "limitnum": PAGE,
            "limittononsuspendedevents": True,
        }
        for _ in range(MAX_PAGES):
            data = self._call(ctx, sesskey, TIMELINE, args)
            items = parse.parse_action_events(data)
            last_id = parse.last_event_id(data)
            result.items.extend(items)
            if len(items) < PAGE or last_id is None:
                result.snapshots.append(SnapshotScope("deadline", "moodle-ajax", ctx.now, end))
                return
            args["aftereventid"] = last_id
        result.warnings.append("more Moodle deadlines than expected; the list is incomplete")


class MoodleContentConnector(_MoodleSession):
    """Sections and activities of this term's Moodle courses.

    Off by default (``JKU_HUB_MOODLE_CONTENT=true``): Moodle's course access check updates the
    owner's "last access to course" time, which lecturers can see. It opens no activity.
    """

    label = "Moodle course content"
    needs_session = True
    interval_s = 6 * 3600

    def __init__(
        self, name: str = "moodle-content", wwwroot: str = "https://moodle.jku.at"
    ) -> None:
        self.name = name
        self.wwwroot = wwwroot.rstrip("/")

    def sync(self, ctx: SyncContext) -> SyncResult:
        sesskey = self._sesskey(ctx.http)
        args = {"classification": "all", "limit": 0, "offset": 0, "sort": "fullname"}
        courses = parse.parse_courses(self._call(ctx, sesskey, COURSES, args))
        day = ctx.now.astimezone(VIENNA).date()
        wanted = [
            c for c in courses if c.term == current_term(day) and c.moodle_course_id is not None
        ]
        result = SyncResult()
        for course in wanted:
            course_id = course.moodle_course_id
            assert course_id is not None
            try:
                data = self._call(ctx, sesskey, STATE, {"courseid": course_id})
                state = parse.parse_course_state(data)
            except SourceChanged as exc:
                # one unreadable course must not hide the others, but it must be visible
                result.warnings.append(f"course {course_id}: {exc}")
                continue
            result.items.extend(self._activities(course_id, state))
            result.snapshots.append(
                SnapshotScope("activity", "moodle-content", moodle_course_id=course_id)
            )
        if wanted and not result.snapshots:
            raise SourceChanged(
                "no Moodle course could be read; first problem: " + result.warnings[0]
            )
        return result

    @staticmethod
    def _activities(course_id: int, state: parse.CourseState) -> list[ActivityItem]:
        order = {cm: n for n, cm in enumerate(x for s in state.sections for x in s.activity_ids)}
        titles = {s.id: s.title for s in state.sections if s.visible}
        return [
            ActivityItem(
                source="moodle-content",
                source_id=str(a.id),
                moodle_course_id=course_id,
                name=a.name,
                module=a.module,
                section=titles[a.section_id],
                position=order.get(a.id, len(order)),
                url=a.url,
            )
            for a in state.activities
            if a.user_visible and a.section_id in titles
        ]

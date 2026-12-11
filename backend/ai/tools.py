"""The chat assistant's tools: JKU Hub's own read endpoints, called in-process.

Each tool is a GET handler of the app, so the model sees exactly what the pages show. The handlers
take only query and path parameters (auth sits in the route's ``dependencies``), read the local
database and never contact JKU. There is no tool that changes anything. Left out on purpose:
settings, the calendar feed, files and downloads, and planner course pages (they fetch from the
Studienhandbuch).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger("jkuhub.chat")

MAX_CHARS = 20_000
TRUNCATED = "\n…(truncated)"


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class WeekArgs(_Args):
    start: date | None = Field(
        default=None,
        description="Any day of the wanted week, YYYY-MM-DD. Default: the current week.",
    )


class DeadlinesArgs(_Args):
    include_done: bool = Field(
        default=False, description="Also deadlines marked done and past ones."
    )
    include_hidden: bool = Field(default=False, description="Also deadlines the owner hid.")


class ExamsArgs(_Args):
    past: bool = Field(default=False, description="Also exams that are over.")


class CoursesArgs(_Args):
    term: Annotated[str, Field(pattern=r"^\d{4}[WS]$")] | None = Field(
        default=None,
        description="Term such as 2026W (winter) or 2027S (summer). Default: the current term.",
    )


class CourseArgs(_Args):
    key: str = Field(
        pattern=r"^\d{4}[WS]-[0-9A-Z]{3}\.[0-9A-Z]{3}$",
        description="Course key <term>-<LVA number>, e.g. 2026W-123.456 (from courses).",
    )


class NewsArgs(_Args):
    limit: int | None = Field(
        default=None, ge=1, le=50, description="How many changes, newest first. Default: 50."
    )
    before: int | None = Field(
        default=None, ge=1, description="Only changes older than this id (next_before) to page."
    )


class SearchArgs(_Args):
    q: str = Field(min_length=1, max_length=60, description="Words to look for.")


class RoomsArgs(_Args):
    q: str = Field(min_length=1, max_length=60, description="A room code or name, e.g. HS 1.")


@dataclass(frozen=True)
class _Tool:
    name: str
    label: str
    path: str
    args: type[_Args]
    description: str


_TOOLS = [
    _Tool(
        "today",
        "Today",
        "/api/today",
        NoArgs,
        "The owner's day now: current time, the next class, today's classes and Zoom meetings, "
        "deadlines in the next 72 hours, and what changed since the last visit.",
    ),
    _Tool(
        "week",
        "Week",
        "/api/week",
        WeekArgs,
        "The timetable of one week (Monday to Sunday): classes and Zoom meetings per day, with "
        "rooms and recent changes (moved, cancelled, new room).",
    ),
    _Tool(
        "deadlines",
        "Deadlines",
        "/api/deadlines",
        DeadlinesArgs,
        "Moodle deadlines (assignments, quizzes), soonest first, with course, due time, done "
        "and overdue state. By default only open ones.",
    ),
    _Tool(
        "exams",
        "Exams",
        "/api/exams",
        ExamsArgs,
        "Exams from KUSSS/myJKU with registration state, and the term's registration periods. "
        "By default only upcoming exams.",
    ),
    _Tool(
        "grades",
        "Grades",
        "/api/grades",
        NoArgs,
        "All grades from myJKU, newest first, with ECTS, the weighted average overall and per "
        "term.",
    ),
    _Tool(
        "study_progress",
        "Study progress",
        "/api/progress",
        NoArgs,
        "Progress through the curriculum: ECTS done of total, per module with its courses and "
        "their status, the StEOP state, and grades not matched to the curriculum.",
    ),
    _Tool(
        "courses",
        "Courses",
        "/api/courses",
        CoursesArgs,
        "The owner's courses of one term with their keys, titles, ECTS, lecturers, grade, open "
        "deadlines and next class, plus the list of terms that have courses.",
    ),
    _Tool(
        "course",
        "Course",
        "/api/courses/{key}",
        CourseArgs,
        "Everything about one course: classes, exams, deadlines, grades and the Moodle course "
        "content (sections and activities).",
    ),
    _Tool(
        "whats_new",
        "What's new",
        "/api/news",
        NewsArgs,
        "Changes detected in the owner's data (new, moved or cancelled classes, new deadlines, "
        "grades, exams, Moodle content), newest first.",
    ),
    _Tool(
        "search",
        "Search",
        "/api/search",
        SearchArgs,
        "Searches courses, classes, deadlines, exams, grades and Moodle content by words.",
    ),
    _Tool(
        "mensa",
        "Mensa",
        "/api/mensa",
        NoArgs,
        "The stored menus of the JKU Mensa restaurants for this week.",
    ),
    _Tool(
        "study_plan",
        "Study plan",
        "/api/planner",
        NoArgs,
        "The owner's study plan: every curriculum course with its status (done, running, open) "
        "and the term it is planned for, and planned ECTS per term.",
    ),
    _Tool(
        "study_time",
        "Study time",
        "/api/timer",
        NoArgs,
        "Study time tracked with the timer: the running session, minutes today and per day this "
        "week, minutes per course in the last 30 days, and recent sessions.",
    ),
    _Tool(
        "rooms",
        "Rooms",
        "/api/rooms/lookup",
        RoomsArgs,
        "Where a JKU room is: building and map link. Returns null for an unknown room.",
    ),
    _Tool(
        "sync_status",
        "Sync status",
        "/api/connectors",
        NoArgs,
        "How fresh the data is: each JKU source with its health, last successful sync, last "
        "error and next scheduled sync.",
    ),
]
_BY_NAME = {t.name: t for t in _TOOLS}


def _definition(tool: _Tool) -> dict[str, Any]:
    schema = tool.args.model_json_schema()
    schema.setdefault("properties", {})
    schema["additionalProperties"] = False
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": schema,
        "eager_input_streaming": True,
    }


TOOLS: list[dict[str, Any]] = [_definition(t) for t in _TOOLS]
LABELS: dict[str, str] = {t.name: t.label for t in _TOOLS}


@dataclass(frozen=True)
class ToolResult:
    content: str
    is_error: bool = False


def run_tool(app: FastAPI, name: str, raw_input: object) -> ToolResult:
    """Runs a tool. Never raises: a failure is an ``is_error`` result safe to show the model."""
    tool = _BY_NAME.get(name)
    if tool is None:
        return ToolResult(f"Unknown tool {name!r}. Available: {', '.join(LABELS)}.", True)
    try:
        args = tool.args.model_validate(raw_input)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}"
            for e in exc.errors(include_url=False, include_input=False)
        )
        return ToolResult(f"Invalid input for {name}: {problems}.", True)
    try:
        result = _route(app, tool.path).endpoint(**args.model_dump(exclude_none=True))
        content = json.dumps(result, ensure_ascii=False, default=jsonable_encoder)
    except HTTPException as exc:
        return ToolResult(f"{tool.label}: {exc.detail} (HTTP {exc.status_code}).", True)
    except Exception as exc:
        # only the type: the message could quote the owner's data
        log.warning("chat tool %s failed: %s", name, type(exc).__name__)
        return ToolResult(f"{tool.label} failed with an internal error.", True)
    if len(content) > MAX_CHARS:
        content = content[: MAX_CHARS - len(TRUNCATED)] + TRUNCATED
    return ToolResult(content)


def _route(app: FastAPI, path: str) -> APIRoute:
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path == path and "GET" in (route.methods or ()):
            return route
    raise LookupError(f"no GET route {path}")

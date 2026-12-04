"""Read-only enforcement: the complete list of requests JKU Hub may send.

Every outgoing request (including each redirect hop) must match one ``Rule``. Anything else
raises ``ForbiddenRequest`` before it leaves the machine. This is deliberately an allow-list:
an unknown endpoint is refused, never "probably fine".

State-changing JKU actions are absent by construction (exam/course (de)registration, disenroll,
calendar-link create/delete, mark-read, logout, settings). Moodle activity pages
(``/mod/*/view.php``, ``/course/view.php``) are excluded too, because visiting them creates
"viewed" log events and can tick completion; the one exception is ``ACTIVITY_VIEW`` (file and
folder pages) for a per-course download the owner confirms in the UI. The IdP and NetIQ hosts are never contacted over
plain HTTP; only the Playwright auth engine talks to them.

See docs/endpoints.md (rows marked NEVER) for the evidence behind each exclusion.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlsplit

IDP_HOSTS = frozenset({"shibboleth.im.jku.at", "access.jku.at"})

# Moodle AJAX functions that only read. Everything else (and every *_set_*, *_update_*,
# *_submit_*, tiny_autosave_* …) is refused.
MOODLE_READ_FUNCTIONS = frozenset(
    {
        "core_course_get_enrolled_courses_by_timeline_classification",
        "core_calendar_get_action_events_by_timesort",
        "core_calendar_get_calendar_monthly_view",
        "core_courseformat_get_state",
        "message_popup_get_popup_notifications",
        "core_webservice_get_site_info",
    }
)


class ForbiddenRequest(Exception):
    """A request outside the allow-list. This is a bug or an attack, never retried."""


Body = Mapping[str, Any] | list[Any] | None
BodyCheck = Callable[[Mapping[str, list[str]], Body], bool]


@dataclass(frozen=True, slots=True)
class Rule:
    host: str
    methods: frozenset[str]
    path: re.Pattern[str]
    body_ok: BodyCheck | None = None  # for non-GET: validates query + body
    note: str = ""


def _p(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"^{pattern}$")


def _moodle_ajax_ok(query: Mapping[str, list[str]], body: Body) -> bool:
    if not isinstance(body, list) or not body:
        return False
    names = {call.get("methodname") for call in body if isinstance(call, dict)}
    info = set(query.get("info", []))
    return names <= MOODLE_READ_FUNCTIONS and info <= MOODLE_READ_FUNCTIONS and None not in names


def _moodle_export_ok(_: Mapping[str, list[str]], body: Body) -> bool:
    if not isinstance(body, Mapping):
        return False
    allowed = {
        "sesskey",
        "_qf__core_calendar_export_form",
        "events[exportevents]",
        "period[timeperiod]",
        "export",
    }
    return "export" in body and set(body) <= allowed


def _kusss_exam_search_ok(query: Mapping[str, list[str]], body: Body) -> bool:
    allowed = {
        "searchDateFrom",
        "searchDateTo",
        "searchLvaNr",
        "searchLvaTitle",
        "searchCourseClass",
    }
    return query.get("search") == ["true"] and (
        body is None or (isinstance(body, Mapping) and set(body) <= allowed)
    )


def _kusss_grade_filter_ok(_: Mapping[str, list[str]], body: Body) -> bool:
    return isinstance(body, Mapping) and set(body) <= {"months", "showNotAgain"}


def _myjku_empty_query_ok(_: Mapping[str, list[str]], body: Body) -> bool:
    return body is None or body == {}


GET = frozenset({"GET"})
POST = frozenset({"POST"})
KUSSS = "www.kusss.jku.at"
MOODLE = "moodle.jku.at"
MYJKU = "my.jku.at"

_KUSSS_READ_PAGES = (
    "index|studentwelcome|published-calendar|ical-multi-form-sz|gradeinfo|listmystudentlvas|"
    "assignment-results|szexaminationlist|studentsettings|timetable-view|timetable-start|"
    "steopinfo|subjectProclamation"
)

RULES: tuple[Rule, ...] = (
    # --- KUSSS -------------------------------------------------------------------------------
    Rule(
        KUSSS, GET, _p(rf"/kusss/({_KUSSS_READ_PAGES})\.action"), note="read-only pages + iCal feed"
    ),
    Rule(
        KUSSS, POST, _p(r"/kusss/szsearchexam\.action"), _kusss_exam_search_ok, "exam search form"
    ),
    Rule(
        KUSSS, POST, _p(r"/kusss/gradeinfo\.action"), _kusss_grade_filter_ok, "grade period filter"
    ),
    # --- myJKU ---------------------------------------------------------------------------------
    Rule(
        MYJKU,
        GET,
        _p(
            r"/api2/(calendar|assignment|student|exam|messages|news|proclamations|course/filter|organization)(/[\w./-]*)?"
        ),
        note="JSON reads",
    ),
    Rule(MYJKU, GET, _p(r"/api2/eprint/selectiveStudySuccess/grades"), note="grades per study"),
    Rule(
        MYJKU,
        POST,
        _p(r"/api2/exam/subject/curricula/my"),
        _myjku_empty_query_ok,
        "a query despite POST",
    ),
    # --- Moodle --------------------------------------------------------------------------------
    Rule(MOODLE, GET, _p(r"/my/(index\.php)?"), note="dashboard: sesskey + login check"),
    Rule(
        MOODLE,
        GET,
        _p(r"/calendar/export(_execute)?\.php"),
        note="calendar export page + tokenized feed",
    ),
    Rule(MOODLE, GET, _p(r"/(webservice/)?pluginfile\.php/.+"), note="file downloads"),
    Rule(MOODLE, POST, _p(r"/lib/ajax/service\.php"), _moodle_ajax_ok, "AJAX, read functions only"),
    Rule(MOODLE, POST, _p(r"/lib/ajax/service-nologin\.php"), _moodle_ajax_ok, "public AJAX"),
    Rule(
        MOODLE,
        POST,
        _p(r"/calendar/export\.php"),
        _moodle_export_ok,
        "export form (computes a URL)",
    ),
    # --- Curriculum (public) -------------------------------------------------------------------
    Rule("studienhandbuch.jku.at", GET, _p(r"/curr/\d+"), note="public curriculum page"),
    Rule("studienhandbuch.jku.at", GET, _p(r"/\d+"), note="public course page"),
    # --- Mensa (public) ------------------------------------------------------------------------
    Rule("menu.jku.at", GET, _p(r"/api/menus"), note="myJKU's own Mensa source"),
    Rule("backend.mensen.at", GET, _p(r"/api"), note="ÖMBG GraphQL (GET)"),
)

# Explicitly refused even if a future rule would match (defence in depth).
_ALWAYS_DENY = re.compile(
    r"disenroll|examinationreg|logout|timetable-edit|lvaregistration|set-locale|"
    r"/mod/[^/]+/view\.php|/course/view\.php|startattempt|/messages/read|/Shibboleth\.sso/(Logout|SLO)",
    re.IGNORECASE,
)


# Opening a file's page in Moodle: only for the per-course download the owner confirms in the UI
# (backend/files). Exactly these query shapes; every other activity page stays refused.
ACTIVITY_VIEW = Rule(
    MOODLE,
    GET,
    _p(r"/mod/(resource|folder)/view\.php"),
    note="file and folder pages, only for a download the owner confirmed (logs 'viewed')",
)
_VIEW_QUERY = {"/mod/resource/view.php": {"id", "redirect"}, "/mod/folder/view.php": {"id"}}
_CMID = re.compile(r"[1-9][0-9]{0,11}")


def _activity_view_ok(host: str, path: str, query: Mapping[str, list[str]]) -> bool:
    keys = _VIEW_QUERY.get(path)
    if host != MOODLE or keys is None or set(query) != keys:
        return False
    if any(len(values) != 1 for values in query.values()):
        return False
    if not _CMID.fullmatch(query["id"][0]):
        return False
    return "redirect" not in keys or query["redirect"] == ["1"]


def check(method: str, url: str, body: Body = None, *, activity_views: bool = False) -> Rule:
    """Return the matching rule or raise ``ForbiddenRequest``.

    ``activity_views`` allows ``ACTIVITY_VIEW`` (and nothing else beyond ``RULES``); only the
    client of a confirmed file download sets it.
    """
    method = method.upper()
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or host in IDP_HOSTS:
        raise ForbiddenRequest(
            f"{method} {parts.scheme}://{host}{parts.path} is not allowed (scheme/IdP)"
        )
    if (
        activity_views
        and method == "GET"
        and not parts.fragment
        and not parts.username
        and parts.port is None
        and _activity_view_ok(host, parts.path, parse_qs(parts.query, keep_blank_values=True))
    ):
        return ACTIVITY_VIEW
    if _ALWAYS_DENY.search(parts.path):
        raise ForbiddenRequest(
            f"{method} {host}{parts.path} is on the deny-list (state-changing or side effect)"
        )
    if ".." in parts.path:
        raise ForbiddenRequest(f"{method} {host}{parts.path}: path traversal")
    query = parse_qs(parts.query, keep_blank_values=True)
    for rule in RULES:
        if rule.host == host and method in rule.methods and rule.path.fullmatch(parts.path):
            if method != "GET" and (rule.body_ok is None or not rule.body_ok(query, body)):
                raise ForbiddenRequest(
                    f"{method} {host}{parts.path}: body/query not allowed ({rule.note})"
                )
            return rule
    raise ForbiddenRequest(f"{method} {host}{parts.path} is not on the allow-list")


def body_for_check(form: Mapping[str, Any] | None, json_body: Any) -> Body:
    if form is not None:
        return dict(form)
    if isinstance(json_body, list | dict):
        return json_body
    if isinstance(json_body, str):
        try:
            parsed = json.loads(json_body)
        except ValueError:
            return None
        return parsed if isinstance(parsed, list | dict) else None
    return None

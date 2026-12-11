"""FastAPI application. The contract is docs/api.md."""

from __future__ import annotations

import logging
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlsplit

import anthropic
import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Engine, or_
from sqlmodel import Session, col, select
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.ai.key import get_api_key
from backend.api import chat, files, integrations, m2, m3, security
from backend.api.serialize import (
    RECENT_CHANGE,
    VIENNA,
    change_json,
    day_start,
    deadline_json,
    event_json,
    iso,
    known_keys,
    meeting_json,
)
from backend.auth.engine import LoginFailed
from backend.auth.session import SessionStore
from backend.core.config import Settings
from backend.core.db import get_state, set_state
from backend.core.http import PoliteClient
from backend.core.models import Change, ConnectorState, CourseEvent, Deadline, from_db, to_db
from backend.files.job import Downloads
from backend.sync.runner import SyncRunner

log = logging.getLogger("jkuhub.api")
LOOPBACK = ("127.0.0.1", "localhost")
VERSION = "0.1.0"
NEW_DEADLINE_LIMIT = 50


@dataclass
class Runtime:
    engine: Engine
    runner: SyncRunner
    settings: Settings
    next_run: Callable[[str], datetime | None] = lambda _: None
    start_scheduler: Callable[[], None] = lambda: None
    stop_scheduler: Callable[[], None] = lambda: None
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    # no cookies: only for public pages
    public_client: Callable[[], PoliteClient] = PoliteClient
    # tests: a stand-in for the ntfy server
    notify_transport: httpx.BaseTransport | None = None
    # runs after manual syncs and logins (the scheduler does the same after its syncs)
    after_sync: Callable[[], object] = lambda: None
    # Moodle file downloads; None: built from the stored JKU session (tests pass their own)
    downloads: Downloads | None = None
    # the stored Anthropic API key, or None (tests pass their own: never the real keyring)
    chat_key: Callable[[], str | None] = get_api_key
    # builds the chat's Anthropic client from the key; None: make_async_client (tests: a mock)
    chat_client: Callable[[str], anthropic.AsyncAnthropic] | None = None


class LoginBody(BaseModel):
    password: str = Field(max_length=1000)


class DeadlinePatch(BaseModel):
    done: bool | None = None
    hidden: bool | None = None


class SyncBody(BaseModel):
    connector: str | None = None


def default_downloads(rt: Runtime) -> Downloads:
    def client() -> PoliteClient:
        # the one client allowed to open file and folder pages (each logs "viewed")
        return PoliteClient(cookies=SessionStore().cookies(), activity_views=True)

    return Downloads(rt.engine, lambda: rt.settings.files_dir, client, now=rt.now)


def create_app(rt: Runtime) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if rt.settings.scheduler:
            rt.start_scheduler()
        yield
        rt.stop_scheduler()

    app = FastAPI(
        title="JKU Hub",
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    throttle = security.LoginThrottle()

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method not in ("GET", "HEAD"):
            # CSRF: JSON only (forces a preflight cross-site) and same origin
            if not request.headers.get("content-type", "").startswith("application/json"):
                return JSONResponse({"detail": "application/json required"}, 415)
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse({"detail": "cross-origin request refused"}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # the loopback names stay allowed: the container's health check asks 127.0.0.1
    hosts = [
        *rt.settings.allowed_hosts,
        *(h for h in LOOPBACK if h not in rt.settings.allowed_hosts),
    ]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    def require_login(request: Request) -> None:
        if not security.session_valid(rt.engine, request.cookies.get(security.COOKIE)):
            raise HTTPException(401, "not authenticated")

    auth = [Depends(require_login)]

    # -- session ----------------------------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": VERSION}

    @app.get("/api/session")
    def session(request: Request) -> dict[str, bool]:
        return {
            "authenticated": security.session_valid(
                rt.engine, request.cookies.get(security.COOKIE)
            ),
            "password_set": security.password_is_set(),
        }

    @app.post("/api/login", status_code=204)
    def login(body: LoginBody) -> Response:
        if throttle.blocked():
            raise HTTPException(429, "too many attempts, try again in a few minutes")
        if not security.verify_ui_password(body.password):
            throttle.failure()
            raise HTTPException(401, "wrong password")
        response = Response(status_code=204)
        response.set_cookie(
            security.COOKIE,
            security.create_session(rt.engine),
            max_age=security.SESSION_DAYS * 86400,
            httponly=True,
            samesite="strict",
            secure=rt.settings.secure_cookie,
        )
        return response

    @app.post("/api/logout", status_code=204)
    def logout(request: Request) -> Response:
        security.end_session(rt.engine, request.cookies.get(security.COOKIE))
        response = Response(status_code=204)
        response.delete_cookie(security.COOKIE)
        return response

    # -- data -------------------------------------------------------------------------------

    def events_between(s: Session, start: datetime, end: datetime) -> list[dict[str, Any]]:
        rows = s.exec(
            select(CourseEvent)
            .where(
                CourseEvent.start < to_db(end),
                # zero-length events exist in the real feed
                or_(col(CourseEvent.end) > to_db(start), col(CourseEvent.start) >= to_db(start)),
            )
            .order_by(col(CourseEvent.start))
        ).all()
        meetings = s.exec(
            select(Deadline).where(
                Deadline.module == "meeting",
                Deadline.due < to_db(end),
                Deadline.due >= to_db(start),
                col(Deadline.removed_at).is_(None),
                col(Deadline.moodle_open).is_(True),
            )
        ).all()
        known = known_keys(s) if meetings else set()
        found = with_changes(s, rows) + [meeting_json(m, known) for m in meetings]
        return sorted(found, key=lambda e: (e["start"], e["id"]))

    def with_changes(s: Session, rows: Sequence[CourseEvent]) -> list[dict[str, Any]]:
        cutoff = to_db(rt.now() - RECENT_CHANGE)
        changes = s.exec(
            select(Change)
            .where(
                Change.item_type == "event",
                col(Change.item_id).in_([r.id for r in rows]),
                Change.detected_at >= cutoff,
            )
            .order_by(col(Change.id))
        ).all()
        latest = {c.item_id: c for c in changes}
        return [event_json(r, latest.get(r.id or 0)) for r in rows]

    def open_deadlines(s: Session) -> list[Deadline]:
        query = (
            select(Deadline)
            .where(col(Deadline.removed_at).is_(None), Deadline.module != "meeting")
            .order_by(col(Deadline.due))
        )
        return list(s.exec(query).all())

    @app.get("/api/today", dependencies=auth)
    def today() -> dict[str, Any]:
        now = rt.now()
        start = day_start(now.astimezone(VIENNA).date())
        with Session(rt.engine) as s:
            upcoming = s.exec(
                select(CourseEvent)
                .where(CourseEvent.start > to_db(now), col(CourseEvent.removed_at).is_(None))
                .order_by(col(CourseEvent.start))
            ).first()
            next_event = with_changes(s, [upcoming])[0] if upcoming is not None else None
            deadlines = open_deadlines(s)
            known = known_keys(s)
            horizon = to_db(now + timedelta(hours=72))
            visit = get_state(s, "last_visit_at")
            since = to_db(datetime.fromisoformat(visit)) if visit else None
            changes: list[Change] = []
            fresh: list[Deadline] = []
            if since is not None:
                changes = list(
                    s.exec(
                        select(Change)
                        .where(Change.detected_at > since)
                        .order_by(col(Change.detected_at).desc())
                        .limit(200)
                    ).all()
                )
                added = {
                    c.item_id for c in changes if c.item_type == "deadline" and c.kind == "added"
                }
                fresh = [d for d in deadlines if d.id in added][:NEW_DEADLINE_LIMIT]
            return {
                "now": now.astimezone(VIENNA).isoformat(),
                "next_event": next_event,
                "minutes_until_next": None
                if upcoming is None
                else int((from_db(upcoming.start) - now).total_seconds() // 60),
                "today": events_between(s, start, start + timedelta(days=1)),
                "deadlines_72h": [
                    deadline_json(d, now, known)
                    for d in deadlines
                    if to_db(now) <= d.due <= horizon
                    and not d.done
                    and not d.hidden
                    and d.moodle_open is not False
                ],
                "new_since_last_visit": {
                    "changes": [
                        change_json(c)
                        for c in changes
                        if not (c.item_type == "deadline" and c.kind == "added")
                    ],
                    "deadlines": [deadline_json(d, now, known) for d in fresh],
                },
                "last_visit_at": datetime.fromisoformat(visit).astimezone(VIENNA).isoformat()
                if visit
                else None,
            }

    @app.post("/api/visit", status_code=204, dependencies=auth)
    def visit() -> Response:
        with Session(rt.engine) as s:
            set_state(s, "last_visit_at", rt.now().isoformat())
            s.commit()
        return Response(status_code=204)

    @app.get("/api/week", dependencies=auth)
    def week(start: Annotated[date | None, Query()] = None) -> dict[str, Any]:
        base = start or rt.now().astimezone(VIENNA).date()
        monday = base - timedelta(days=base.weekday())
        with Session(rt.engine) as s:
            days: list[dict[str, Any]] = []
            for offset in range(7):
                day = monday + timedelta(days=offset)
                events = events_between(s, day_start(day), day_start(day + timedelta(days=1)))
                days.append({"date": day.isoformat(), "events": events})
            changes = {
                e["change"]["id"]: e["change"] for d in days for e in d["events"] if e["change"]
            }
            # classes that were moved out of this week no longer appear in its days
            begin, end = day_start(monday), day_start(monday + timedelta(days=7))
            recent = s.exec(
                select(Change).where(
                    Change.item_type == "event",
                    Change.kind == "moved",
                    Change.detected_at >= to_db(rt.now() - RECENT_CHANGE),
                )
            ).all()
            for c in recent:
                old = (c.old or {}).get("start")
                if old and begin <= datetime.fromisoformat(old) < end:
                    changes[c.id] = change_json(c)
        return {"week_start": monday.isoformat(), "days": days, "changes": list(changes.values())}

    @app.get("/api/deadlines", dependencies=auth)
    def deadlines(include_done: bool = False, include_hidden: bool = False) -> list[dict[str, Any]]:
        now = rt.now()
        with Session(rt.engine) as s:
            known = known_keys(s)
            rows = [
                d
                for d in open_deadlines(s)
                if (include_done or not d.done)
                and (include_hidden or not d.hidden)
                # past entries only while Moodle still asks for action
                and (d.due >= to_db(now) or d.moodle_open is True or include_done)
            ]
            return [deadline_json(d, now, known) for d in rows]

    @app.patch("/api/deadlines/{deadline_id}", dependencies=auth)
    def patch_deadline(deadline_id: int, body: DeadlinePatch) -> dict[str, Any]:
        with Session(rt.engine) as s:
            row = s.get(Deadline, deadline_id)
            if row is None:
                raise HTTPException(404, "no such deadline")
            if body.done is not None:
                row.done = body.done
            if body.hidden is not None:
                row.hidden = body.hidden
            s.add(row)
            s.commit()
            s.refresh(row)
            return deadline_json(row, rt.now(), known_keys(s))

    m2.register(app, rt, auth)
    m3.register(app, rt, auth)
    integrations.register(app, rt, auth)
    chat.register(app, rt, auth)
    files.register(app, rt, auth, rt.downloads or default_downloads(rt))

    # -- connectors -------------------------------------------------------------------------

    @app.get("/api/connectors", dependencies=auth)
    def connectors() -> list[dict[str, Any]]:
        out = []
        with Session(rt.engine) as s:
            for name, connector in rt.runner.connectors.items():
                state = s.get(ConnectorState, name) or ConnectorState(name=name)
                upcoming = rt.next_run(name)
                out.append(
                    {
                        "name": name,
                        "label": connector.label,
                        "health": state.health,
                        "last_success_at": iso(state.last_success_at),
                        "last_error": state.last_error,
                        "last_error_at": iso(state.last_error_at),
                        "next_run_at": upcoming.astimezone(VIENNA).isoformat()
                        if upcoming
                        else None,
                        "running": rt.runner.running == name,
                    }
                )
        return out

    @app.post("/api/sync", status_code=202, dependencies=auth)
    def sync(body: Annotated[SyncBody, Body()]) -> dict[str, list[str]]:
        names = [body.connector] if body.connector else list(rt.runner.connectors)
        unknown = [n for n in names if n not in rt.runner.connectors]
        if unknown:
            raise HTTPException(404, "no such connector")

        def work() -> None:
            for name in names:
                rt.runner.run(name)
            rt.after_sync()

        threading.Thread(target=work, name="manual-sync", daemon=True).start()
        return {"started": names}

    @app.post("/api/auth/relogin", status_code=202, dependencies=auth)
    def relogin() -> dict[str, str]:
        if rt.runner.auth.busy:
            raise HTTPException(409, "a login is already in progress")

        def work() -> None:
            try:
                if rt.settings.headless:
                    rt.runner.auth.login(headed=False, owner_requested=True)
                else:
                    rt.runner.auth.login(headed=True)
            except LoginFailed as exc:
                log.warning("manual login failed: %s", exc)
                rt.runner.note_failed_manual_login(str(exc))
                return
            with Session(rt.engine) as s:
                waiting = {
                    c.name
                    for c in s.exec(select(ConnectorState)).all()
                    if c.health == "auth_required"
                }
            for name, connector in rt.runner.connectors.items():
                if connector.needs_session or name in waiting:
                    rt.runner.run(name)
            rt.after_sync()

        threading.Thread(target=work, name="relogin", daemon=True).start()
        return {"status": "started"}

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
    def unknown_api(path: str) -> Response:
        raise HTTPException(404, "no such endpoint")

    # -- static frontend (single-page app) --------------------------------------------------

    root = rt.settings.frontend_dir.resolve()

    @app.get("/{path:path}")
    def frontend(path: str) -> Response:
        target = (root / path).resolve()
        if path and target.is_relative_to(root) and target.is_file():
            return FileResponse(target)
        index = root / "index.html"
        if not index.is_file():
            return JSONResponse({"detail": "frontend not built (npm run build in frontend/)"}, 503)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app

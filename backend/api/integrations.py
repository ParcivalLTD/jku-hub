"""Milestone 3, part 2: settings, calendar feed, notifications test, local AI (docs/api.md)."""

from __future__ import annotations

import hmac
import logging
import re
import secrets as token_source
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Annotated, Any
from urllib.parse import urlsplit

from fastapi import Body, FastAPI, HTTPException, Response
from pydantic import BaseModel
from sqlmodel import Session, col, select

from backend.ai.ollama import AiError, Ollama
from backend.ai.weekly import SYSTEM, build_prompt
from backend.api.serialize import VIENNA, day_start
from backend.core import calfeed, secrets
from backend.core.db import get_state
from backend.core.models import CourseEvent, Deadline, Exam, StoredFact, to_db
from backend.notify import ntfy, service
from backend.notify.job import NotConfigured, Notifier

if TYPE_CHECKING:
    from backend.api.app import Runtime

log = logging.getLogger("jkuhub.api")
FEED_BLOB = "calendar-feed"  # encrypted blob: {"secret": "..."}
_SECRET_RE = re.compile(r"[A-Za-z0-9_-]{43}")  # secrets.token_urlsafe(32)


def feed_secret() -> str | None:
    stored = secrets.get_json(FEED_BLOB)
    value = stored.get("secret") if isinstance(stored, dict) else None
    return value if isinstance(value, str) and _SECRET_RE.fullmatch(value) else None


def feed_path(secret: str) -> str:
    return f"/feed/{secret}.ics"


class PlanBody(BaseModel):
    week_start: date | None = None


def _ollama(rt: Runtime) -> Ollama:
    s = rt.settings
    return Ollama(s.ai_url, allow_remote=s.ai_allow_remote, transport=rt.ai_transport)


def _pick_model(rt: Runtime) -> str:
    installed = _ollama(rt).models()
    wanted = rt.settings.ai_model
    if wanted:
        if wanted not in installed and f"{wanted}:latest" not in installed:
            raise AiError(f"the model {wanted} is not installed in Ollama")
        return wanted
    if not installed:
        raise AiError("no model is installed in Ollama")
    return installed[0]


def ai_status(rt: Runtime) -> dict[str, Any]:
    if not rt.settings.ai:
        return {"enabled": False, "model": rt.settings.ai_model, "reachable": None}
    try:
        model = _pick_model(rt)
    except AiError:
        return {"enabled": True, "model": rt.settings.ai_model, "reachable": False}
    return {"enabled": True, "model": model, "reachable": True}


def notifications_status(rt: Runtime) -> dict[str, Any]:
    url = rt.settings.ntfy_url
    target = None
    if url:
        parts = urlsplit(url)
        target = f"{parts.hostname or ''}{parts.path}"  # never the token or credentials
    with Session(rt.engine) as s:
        sent, error = get_state(s, service.LAST_SENT), get_state(s, service.LAST_ERROR)
    return {
        "configured": bool(url),
        "target": target,
        "details": rt.settings.ntfy_details,
        "last_sent_at": datetime.fromisoformat(sent).astimezone(VIENNA).isoformat()
        if sent
        else None,
        "last_error": error or None,
        "refused": ntfy.refusal(url, allow_public=rt.settings.ntfy_allow_public) if url else None,
    }


def register(app: FastAPI, rt: Runtime, auth: list[Any]) -> None:
    @app.get("/api/settings", dependencies=auth)
    def settings() -> dict[str, Any]:
        secret = feed_secret()
        return {
            "feed": {"enabled": secret is not None, "path": feed_path(secret) if secret else None},
            "notifications": notifications_status(rt),
            "ai": ai_status(rt),
            "moodle_content": rt.settings.moodle_content,
        }

    @app.post("/api/feed/rotate", dependencies=auth)
    def rotate() -> dict[str, str]:
        secret = token_source.token_urlsafe(32)
        secrets.put_json(FEED_BLOB, {"secret": secret})
        return {"path": feed_path(secret)}

    @app.post("/api/feed/disable", status_code=204, dependencies=auth)
    def disable() -> Response:
        secrets.delete_blob(FEED_BLOB)
        return Response(status_code=204)

    # Calendar apps cannot log in: the secret in the path is the only protection.
    @app.api_route("/feed/{secret}.ics", methods=["GET", "HEAD"])
    def feed(secret: str) -> Response:
        expected = feed_secret()
        if (
            expected is None
            or not _SECRET_RE.fullmatch(secret)
            or not hmac.compare_digest(secret.encode(), expected.encode())
        ):
            raise HTTPException(404, "not found")
        now = rt.now()
        since = to_db(now - calfeed.PAST)
        with Session(rt.engine) as s:
            body = calfeed.build_feed(
                s.exec(select(CourseEvent).where(col(CourseEvent.end) >= since)).all(),
                s.exec(select(Exam).where(col(Exam.start) >= since - calfeed.PAST)).all(),
                s.exec(select(Deadline).where(col(Deadline.due) >= since)).all(),
                (stored.value if (stored := s.get(StoredFact, "myjku:terms")) else None),
                now,
            )
        return Response(
            body,
            media_type="text/calendar; charset=utf-8",
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": 'inline; filename="jku-hub.ics"',
                "X-Robots-Tag": "noindex",
            },
        )

    @app.post("/api/notifications/test", status_code=204, dependencies=auth)
    def notifications_test() -> Response:
        try:
            Notifier(rt.engine, rt.settings, transport=rt.notify_transport).test()
        except NotConfigured as exc:
            raise HTTPException(409, str(exc)) from None
        except ntfy.NotifyError as exc:
            raise HTTPException(502, str(exc)) from None
        return Response(status_code=204)

    @app.post("/api/ai/weekly-plan", dependencies=auth)
    def weekly_plan(body: Annotated[PlanBody, Body()]) -> dict[str, Any]:
        if not rt.settings.ai:
            raise HTTPException(409, "the local AI is off (JKU_HUB_AI=true switches it on)")
        now = rt.now()
        base = body.week_start or now.astimezone(VIENNA).date()
        monday = base - timedelta(days=base.weekday())
        begin, end = day_start(monday), day_start(monday + timedelta(days=7))
        with Session(rt.engine) as s:
            prompt = build_prompt(
                monday,
                now,
                s.exec(
                    select(CourseEvent).where(
                        CourseEvent.start >= to_db(begin), CourseEvent.start < to_db(end)
                    )
                ).all(),
                s.exec(
                    select(Deadline).where(
                        Deadline.due >= to_db(min(now, begin)),
                        Deadline.due < to_db(end + calfeed.PAST),
                    )
                ).all(),
                s.exec(select(Exam).where(Exam.start >= to_db(min(now, begin)))).all(),
            )
        try:
            model = _pick_model(rt)
            text = _ollama(rt).chat(model, SYSTEM, prompt)
        except AiError as exc:
            log.warning("weekly plan failed: %s", exc)
            raise HTTPException(503, str(exc)) from None
        return {
            "text": text,
            "model": model,
            "generated_at": now.astimezone(VIENNA).isoformat(),
            "week_start": monday.isoformat(),
        }

    @app.api_route("/feed/{rest:path}", methods=["GET", "HEAD"])
    def no_feed(rest: str) -> Response:
        raise HTTPException(404, "not found")

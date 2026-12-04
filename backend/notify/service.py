"""One notification run: due messages -> dedupe -> baseline or send -> record.

Call ``run_notifications`` after syncs with a fresh session; it commits after every message.

State, without schema changes:

* ``Notification``: one row per key (``kind`` = key, ``title``, ``body``, ``created_at``,
  ``sent_at``). A key with a row is never sent again, unless it waits for a retry. ``sent_at`` is
  set only when the ntfy server accepted the message, so ``max(sent_at)`` is the last delivery.
* AppState ``notify:baseline`` (ISO time): the first run has happened. While it is missing, a run
  records everything due as rows with ``sent_at`` NULL and sends nothing, so switching
  notifications on never floods the phone. (An empty Notification table is no usable marker:
  nothing may have been due on the first run.) Runs without a usable target URL change nothing,
  so the baseline happens when notifications are actually switched on.
* AppState ``notify:retries``: JSON ``{key: failed attempts}`` of the keys waiting for a retry.
* AppState ``notify:last_sent_at``: UTC ISO time of the last delivery (``max(sent_at)``).
* AppState ``notify:last_error``: the latest delivery problem (safe text: never a token, topic or
  message); removed by a run that delivered something without any failure. A refused target URL
  is not stored there (the settings page checks the URL itself); the summary returns it.

Delivery order: high priority first, retries after fresh messages. The first failure ends the
sending of this run (the server is down or refuses us); the remaining messages wait for the next
run without using up retries. A failed key is retried at the next runs, at most ``MAX_RETRIES``
times (1 + 3 attempts), then dropped: its row keeps ``sent_at`` NULL, so it is never sent. A retry
is only sent while its rule still makes it due; otherwise (a reminder for a deadline that passed
or was marked done) it is dropped at once.

Changes are only looked at for ``CHANGE_WINDOW`` after they were detected; older ones are old news.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from backend.core.db import get_state, set_state
from backend.core.models import (
    AppState,
    Change,
    ConnectorState,
    CourseEvent,
    Deadline,
    Exam,
    Notification,
    StoredFact,
    from_db,
    to_db,
)
from backend.notify import ntfy, rules
from backend.notify.ntfy import NotifyError
from backend.notify.rules import Message

log = logging.getLogger(__name__)

MAX_RETRIES = 3
CHANGE_WINDOW = timedelta(days=7)
TERMS_FACT = "myjku:terms"
BASELINE = "notify:baseline"
RETRIES = "notify:retries"
LAST_ERROR = "notify:last_error"
LAST_SENT = "notify:last_sent_at"
_RANK = {p: i for i, p in enumerate(rules.PRIORITIES)}

Sender = Callable[[Message], None]


class NotifySettings(Protocol):
    """``backend.core.config.Settings`` fits; tests may pass any object with these fields."""

    @property
    def ntfy_url(self) -> str | None: ...

    @property
    def ntfy_details(self) -> bool: ...

    @property
    def ntfy_allow_public(self) -> bool: ...


@dataclass(slots=True)
class Summary:
    sent: int = 0
    skipped: int = 0  # due, but already recorded (sent, baselined or dropped)
    failed: int = 0
    deferred: int = 0  # not tried: an earlier message of this run failed
    baseline: bool = False  # first run: everything due was recorded without sending
    last_error: str | None = None


def run_notifications(
    session: Session, now: datetime, settings: NotifySettings, sender: Sender
) -> Summary:
    """Send what is due and not sent yet. Never raises because a message could not be sent."""
    summary = Summary()
    if not settings.ntfy_url:
        return summary
    refused = ntfy.refusal(settings.ntfy_url, allow_public=settings.ntfy_allow_public)
    if refused is not None:
        summary.last_error = refused
        return summary
    now = to_db(now)
    due = rules.due_messages(load_snapshot(session, now), now, details=settings.ntfy_details)
    recorded = _recorded(session, [m.key for m in due])

    if get_state(session, BASELINE) is None:
        for message in due:
            if message.key not in recorded:
                session.add(_row(message, now, sent_at=None))
        summary.baseline, summary.skipped = True, len(due)
        set_state(session, BASELINE, now.isoformat())
        session.commit()
        return summary

    retries = _load_retries(session)
    due_keys = {m.key for m in due}
    for key in [k for k in retries if k not in due_keys]:
        del retries[key]  # no longer due: dropped
    queue: list[Message] = []
    for message in due:
        row = recorded.get(message.key)
        if row is not None and (row.sent_at is not None or message.key not in retries):
            summary.skipped += 1
        else:
            queue.append(message)
    queue.sort(key=lambda m: (m.key in retries, _RANK[m.priority]))

    for message in queue:
        if summary.failed:
            summary.deferred += 1
            continue
        row = recorded.get(message.key)
        try:
            sender(message)
        except Exception as exc:  # one message must never break the run
            error = (
                str(exc)
                if isinstance(exc, NotifyError)
                else f"internal error ({type(exc).__name__})"
            )
            attempts = retries.get(message.key, 0) + 1
            if attempts > MAX_RETRIES:
                retries.pop(message.key, None)
                error = f"{error}; gave up on one message after {attempts} attempts"
            else:
                retries[message.key] = attempts
            if row is None:
                session.add(_row(message, now, sent_at=None))
            summary.failed += 1
            summary.last_error = error
            set_state(session, LAST_ERROR, error)
            log.warning("notification not sent: %s", error)
        else:
            if row is None:
                session.add(_row(message, now, sent_at=now))
            else:
                row.title, row.body, row.sent_at = message.title, message.body, now
                session.add(row)
            retries.pop(message.key, None)
            set_state(session, LAST_SENT, now.isoformat())
            summary.sent += 1
        _save_retries(session, retries)
        session.commit()

    _save_retries(session, retries)
    if summary.sent and summary.last_error is None:
        stale = session.get(AppState, LAST_ERROR)
        if stale is not None:
            session.delete(stale)
    session.commit()
    return summary


def load_snapshot(session: Session, now: datetime) -> rules.Snapshot:
    """The rows the rules need at ``now``: recent changes and what reminders could be due."""
    now = to_db(now)
    changes = session.exec(
        select(Change).where(Change.detected_at >= now - CHANGE_WINDOW).order_by(col(Change.id))
    ).all()
    ids: dict[str, set[int]] = defaultdict(set)
    for change in changes:
        ids[change.item_type].add(change.item_id)
    deadlines = session.exec(
        select(Deadline).where(
            or_(
                col(Deadline.id).in_(ids["deadline"]),
                and_(
                    col(Deadline.removed_at).is_(None),
                    col(Deadline.due) > now,
                    col(Deadline.due) <= now + rules.DUE_SOON,
                ),
            )
        )
    ).all()
    exams = session.exec(
        select(Exam).where(
            or_(
                col(Exam.id).in_(ids["exam"]),
                and_(
                    col(Exam.removed_at).is_(None),
                    or_(col(Exam.registration_end) > now, col(Exam.unregister_deadline) > now),
                ),
            )
        )
    ).all()
    events = session.exec(select(CourseEvent).where(col(CourseEvent.id).in_(ids["event"]))).all()
    terms = session.get(StoredFact, TERMS_FACT)
    return rules.Snapshot(
        changes=changes,
        deadlines=deadlines,
        exams=exams,
        events=events,
        connectors=session.exec(select(ConnectorState)).all(),
        terms=terms.value if terms is not None else None,
        auth_sent=_auth_sent(session),
    )


def _auth_sent(session: Session) -> dict[str, datetime]:
    newest: dict[str, datetime] = {}
    rows = session.exec(select(Notification).where(col(Notification.kind).startswith("auth:")))
    for row in rows.all():
        name = row.kind.removeprefix("auth:").partition(":")[0]
        created = from_db(row.created_at)
        if name not in newest or created > newest[name]:
            newest[name] = created
    return newest


def _recorded(session: Session, keys: Sequence[str]) -> dict[str, Notification]:
    found: dict[str, Notification] = {}
    if not keys:
        return found
    for row in session.exec(select(Notification).where(col(Notification.kind).in_(keys))).all():
        known = found.get(row.kind)
        if known is None or (known.sent_at is None and row.sent_at is not None):
            found[row.kind] = row
    return found


def _row(message: Message, now: datetime, *, sent_at: datetime | None) -> Notification:
    return Notification(
        kind=message.key, title=message.title, body=message.body, created_at=now, sent_at=sent_at
    )


def _load_retries(session: Session) -> dict[str, int]:
    raw = get_state(session, RETRIES)
    try:
        value = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    if not isinstance(value, dict):
        return {}
    return {
        k: v
        for k, v in value.items()
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v > 0
    }


def _save_retries(session: Session, retries: dict[str, int]) -> None:
    set_state(session, RETRIES, json.dumps(retries, sort_keys=True))

"""Run connectors one at a time, persist results and keep health truthful.

Every outcome ends up in ``ConnectorState``/``SyncRun`` with a message that is safe to show.
Nothing is swallowed: unexpected errors become "broken" and are logged without URLs or values.
"""

from __future__ import annotations

import logging
import threading
import traceback
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import Engine
from sqlmodel import Session, select

from backend.auth.engine import AuthEngine, LoginFailed
from backend.auth.session import SessionStore
from backend.connectors.base import (
    AuthRequired,
    Connector,
    ConnectorError,
    Health,
    SourceChanged,
    SyncContext,
    SyncResult,
    Unavailable,
)
from backend.core import search
from backend.core.db import get_state, set_state
from backend.core.diff import Differ, DiffStats
from backend.core.http import PoliteClient
from backend.core.models import ConnectorState, StoredFact, SyncRun, from_db, to_db
from backend.core.rawstore import RawStore

log = logging.getLogger("jkuhub.sync")
ClientFactory = Callable[[SessionStore], PoliteClient]


def default_client(store: SessionStore) -> PoliteClient:
    return PoliteClient(cookies=store.cookies(), raw_store=RawStore())


class SyncRunner:
    def __init__(
        self,
        engine: Engine,
        connectors: list[Connector],
        store: SessionStore,
        auth: AuthEngine,
        client_factory: ClientFactory = default_client,
    ) -> None:
        self.engine = engine
        self.connectors = {c.name: c for c in connectors}
        self.store = store
        self.auth = auth
        self.client_factory = client_factory
        self._lock = threading.Lock()  # one connector at a time
        self.running: str | None = None

    def run(self, name: str, *, accept_removals: bool = False) -> Health:
        connector = self.connectors[name]
        with self._lock:
            self.running = name
            try:
                return self._run(connector, accept_removals)
            finally:
                self.running = None

    def _run(self, connector: Connector, accept_removals: bool) -> Health:
        started = datetime.now(UTC)
        with Session(self.engine) as s:
            run = SyncRun(connector=connector.name, started_at=to_db(started))
            s.add(run)
            s.commit()
            run_id = run.id
        stats, warnings, error = DiffStats(), list[str](), None
        try:
            result = self._fetch(connector, started)
            warnings = result.warnings
            with Session(self.engine) as s:
                key = f"baseline:{connector.name}"
                differ = Differ(
                    s,
                    started,
                    baseline=get_state(s, key) is None,
                    accept_removals=accept_removals,
                )
                stats = differ.apply(result)
                s.flush()
                search.rebuild(s)
                set_state(s, key, started.isoformat())
                s.commit()  # all or nothing: a rejected snapshot changes no data
            health = Health.DEGRADED if warnings else Health.OK
            error = "; ".join(warnings) or None
        except AuthRequired as exc:
            health, error = Health.AUTH_REQUIRED, str(exc)
        except SourceChanged as exc:
            health, error = Health.BROKEN, str(exc)
        except (Unavailable, ConnectorError) as exc:
            health, error = Health.DEGRADED, str(exc)
        except Exception as exc:
            # frames only: exception texts can contain URLs with tokens
            frames = traceback.extract_tb(exc.__traceback__)
            where = " > ".join(f"{f.name}:{f.lineno}" for f in frames[-4:])
            log.error("%s failed: %s at %s", connector.name, type(exc).__name__, where)
            health = Health.BROKEN
            error = f"internal error ({type(exc).__name__}); see the JKU Hub log"
        failed = health is not Health.OK and not (health is Health.DEGRADED and warnings)
        self._record(connector.name, run_id, health, stats, error, failed)
        return health

    def _fetch(self, connector: Connector, now: datetime) -> SyncResult:
        if connector.needs_session and not self.store.exists():
            self._login(connector, "not logged in to JKU yet")
        try:
            return self._fetch_once(connector, now)
        except AuthRequired as exc:
            if not connector.needs_session:
                raise
            self._login(connector, str(exc))
            return self._fetch_once(connector, now)

    def _login(self, connector: Connector, reason: str) -> None:
        try:
            self.auth.login(headed=False)
        except LoginFailed as exc:
            raise AuthRequired(f"{reason}; {exc}") from exc

    def _fetch_once(self, connector: Connector, now: datetime) -> SyncResult:
        with Session(self.engine) as s:
            state = s.get(ConnectorState, connector.name)
            since = from_db(state.last_success_at) if state and state.last_success_at else None
            facts = {f.key: f.value for f in s.exec(select(StoredFact)).all()}
        with self.client_factory(self.store) as http:
            result = connector.sync(SyncContext(http=http, now=now, since=since, facts=facts))
            if connector.needs_session:
                self.store.update(http.cookies)
            return result

    def note_failed_manual_login(self, reason: str) -> None:
        """Make a failed headed login visible on every source that still waits for it."""
        with Session(self.engine) as s:
            for name, connector in self.connectors.items():
                state = s.get(ConnectorState, name)
                if connector.needs_session and (state is None or state.health != Health.OK.value):
                    state = state or ConnectorState(name=name)
                    state.health = Health.AUTH_REQUIRED.value
                    state.last_error = f"manual login failed: {reason}"
                    state.last_error_at = to_db(datetime.now(UTC))
                    s.add(state)
            s.commit()

    def _record(
        self,
        name: str,
        run_id: int | None,
        health: Health,
        stats: DiffStats,
        error: str | None,
        failed: bool,
    ) -> None:
        now = to_db(datetime.now(UTC))
        with Session(self.engine) as s:
            run = s.get(SyncRun, run_id)
            if run is not None:
                run.finished_at = now
                run.status = health.value if health is not Health.BROKEN else "error"
                run.items, run.added = stats.items, stats.added
                run.changed, run.removed, run.error = stats.changed, stats.removed, error
                s.add(run)
            state = s.get(ConnectorState, name) or ConnectorState(name=name)
            state.health = health.value
            if not failed:
                state.last_success_at = now
                state.consecutive_failures = 0
            else:
                state.consecutive_failures += 1
            state.last_error = error
            if error:
                state.last_error_at = now
            s.add(state)
            s.commit()

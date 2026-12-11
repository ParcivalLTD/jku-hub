"""Schema migrations. Every migration starts with a full backup and runs in one transaction."""

from __future__ import annotations

import contextlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from backend.core.models import SCHEMA_VERSION


class MigrationError(RuntimeError):
    pass


def _v1_to_v2(c: sqlite3.Connection) -> None:
    # Tables that milestone 1 created but never filled; their layout changes.
    for table in ("exam", "examregistration", "grade", "file", "announcement"):
        exists = c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if not exists:
            continue
        rows = c.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608 - fixed names
        if rows:
            raise MigrationError(f"table {table} unexpectedly contains {rows} rows")
        c.execute(f"DROP TABLE {table}")
    c.execute("ALTER TABLE course ADD COLUMN lecturers JSON")
    c.execute("ALTER TABLE course ADD COLUMN hours_per_week FLOAT")
    c.execute("ALTER TABLE course ADD COLUMN code VARCHAR")
    c.execute("ALTER TABLE deadline ADD COLUMN ends_at DATETIME")


def _v2_to_v3(c: sqlite3.Connection) -> None:
    """Only new tables (plan, course pages, study times); they are created at start-up."""


def _v3_to_v4(c: sqlite3.Connection) -> None:
    """Only a new table (downloaded Moodle files); it is created at start-up."""


def _v4_to_v5(c: sqlite3.Connection) -> None:
    """Only new tables (chat threads, their messages, monthly usage); created at start-up."""


STEPS = {1: _v1_to_v2, 2: _v2_to_v3, 3: _v3_to_v4, 4: _v4_to_v5}


def migrate(path: Path) -> list[int]:
    """Bring an existing database to SCHEMA_VERSION. Returns the versions it passed through."""
    if not path.exists():
        return []
    with contextlib.closing(sqlite3.connect(path, isolation_level=None, timeout=30)) as c:
        has_state = c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='appstate'"
        ).fetchone()
        if not has_state:
            return []
        row = c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone()
        version = int(row[0]) if row else SCHEMA_VERSION
        if version == SCHEMA_VERSION:
            return []
        if version > SCHEMA_VERSION:
            raise MigrationError(
                f"the database (version {version}) is newer than this JKU Hub ({SCHEMA_VERSION})"
            )
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        backup = path.with_name(f"{path.stem}.v{version}-{stamp}.bak.sqlite3")
        with contextlib.closing(sqlite3.connect(backup)) as target:
            c.backup(target)
        done = []
        c.execute("BEGIN IMMEDIATE")
        try:
            while version < SCHEMA_VERSION:
                step = STEPS.get(version)
                if step is None:
                    raise MigrationError(f"no migration from version {version}")
                step(c)
                version += 1
                done.append(version)
            c.execute("UPDATE appstate SET value=? WHERE key='schema_version'", (str(version),))
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        return done

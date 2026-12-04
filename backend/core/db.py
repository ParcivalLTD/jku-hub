"""SQLite engine and key/value app state."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, event
from sqlmodel import Session, SQLModel, create_engine

from backend.core import models
from backend.core.migrate import migrate
from backend.core.paths import data_dir


def make_engine(path: Path | None = None) -> Engine:
    path = path or data_dir() / "jku-hub.sqlite3"
    migrate(path)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(connection: Any, _: Any) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        version = get_state(session, "schema_version")
        if version is None:
            set_state(session, "schema_version", str(models.SCHEMA_VERSION))
            session.commit()
        elif version != str(models.SCHEMA_VERSION):
            raise RuntimeError(
                f"database schema version {version} does not match this build "
                f"({models.SCHEMA_VERSION})"
            )
    return engine


def get_state(session: Session, key: str) -> str | None:
    row = session.get(models.AppState, key)
    return row.value if row else None


def set_state(session: Session, key: str, value: str) -> None:
    session.merge(models.AppState(key=key, value=value))

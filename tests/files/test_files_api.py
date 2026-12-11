"""The per-course file download routes (backend/api/files.py) and the v3 -> v4 migration.

No network: Moodle is tests/files/fake_moodle.py behind httpx.MockTransport.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import keyring
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, select

from backend.api import security
from backend.api.app import Runtime, create_app, default_downloads
from backend.connectors.base import SyncResult
from backend.core.config import Settings
from backend.core.db import make_engine
from backend.core.models import SCHEMA_VERSION, Course, Deadline, DownloadedFile
from backend.files.job import Downloads
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner
from tests.files.fake_moodle import FakeMoodle

NOW = datetime(2030, 10, 9, 8, 0, tzinfo=UTC)
KEY = "2030W-123.456"
URL = f"/api/courses/{KEY}/files"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path / "data"))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


def course(source_id: str, **fields: Any) -> Course:
    values: dict[str, Any] = {
        "source": "moodle",
        "source_id": source_id,
        "first_seen_at": NOW,
        "updated_at": NOW,
        "content_hash": "x",
        "name": "Drachenkunde 1 (VL+UE)",
        "lva_nrs": ["123.456"],
        "term": "2030W",
        "moodle_course_id": 7,
    }
    values.update(fields)
    return Course(**values)


@dataclass
class Env:
    client: TestClient
    anonymous: TestClient
    engine: Engine
    moodle: FakeMoodle
    downloads: Downloads
    base: Path

    def seed(self, *rows: SQLModel) -> None:
        with Session(self.engine) as s:
            s.add_all(rows)
            s.commit()

    def start(self, **body: Any) -> Any:
        return self.client.post(URL, json={"confirm": True, **body})


@pytest.fixture
def env(tmp_path: Path) -> Env:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(SyncResult()))
    base = tmp_path / "Uni"
    moodle = FakeMoodle()
    downloads = Downloads(r.engine, lambda: base, moodle.client, now=lambda: NOW)
    rt = Runtime(
        r.engine,
        r,
        Settings(scheduler=False, allowed_hosts=["testserver"], files_dir=base),
        now=lambda: NOW,
        downloads=downloads,
    )
    app = create_app(rt)
    client = TestClient(app)
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return Env(client, TestClient(app), r.engine, moodle, downloads, base)


def test_everything_needs_login(env: Env) -> None:
    env.seed(course("7"))
    assert env.anonymous.get(URL).status_code == 401
    assert env.anonymous.post(URL, json={"confirm": True}).status_code == 401
    assert env.anonymous.post("/api/files/stop", json={}).status_code == 401
    assert env.moodle.requests == []


def test_nothing_downloaded_yet(env: Env) -> None:
    env.seed(course("7"))
    got = env.client.get(URL).json()
    assert got == {
        "courses": [
            {
                "moodle_course_id": 7,
                "name": "Drachenkunde 1 (VL+UE)",
                "folder": str(env.base / "2030W" / "Drachenkunde 1 (VL+UE)"),
                "files": [],
            }
        ],
        "job": None,
        "busy_with": None,
    }
    assert env.moodle.requests == []  # looking never asks Moodle


def test_a_course_without_moodle(env: Env) -> None:
    env.seed(course("7", moodle_course_id=None), course("m", source="myjku"))
    assert env.client.get(URL).json()["courses"] == []
    assert env.start().status_code == 404
    assert env.moodle.requests == []


def test_removed_and_other_courses_are_not_listed(env: Env) -> None:
    env.seed(
        course("7", removed_at=NOW),
        course("8", moodle_course_id=8, lva_nrs=["999.999"]),
        course("9", moodle_course_id=9, term="2031S"),
    )
    assert env.client.get(URL).json()["courses"] == []


def test_a_course_split_over_two_moodle_courses_and_duplicates(env: Env) -> None:
    env.seed(
        course("7", name="B Übung"),
        course("7b", source="kusss-moodle", name="B Übung"),  # same Moodle course twice
        course("8", moodle_course_id=8, name="A Vorlesung", lva_nrs=["111.111", "123.456"]),
    )
    got = env.client.get(URL).json()["courses"]
    assert [(c["moodle_course_id"], c["name"]) for c in got] == [(8, "A Vorlesung"), (7, "B Übung")]


def test_bad_key(env: Env) -> None:
    for key in ("x", "2030W-123.456x", "..", "2030W-123.45%2F"):
        assert env.client.get(f"/api/courses/{key}/files").status_code == 404
        assert env.client.post(f"/api/courses/{key}/files", json={"confirm": True}).status_code in (
            404,
            405,
        )
    assert env.moodle.requests == []


@pytest.mark.parametrize("body", [{}, {"confirm": False}, {"again": True}])
def test_without_confirmation_nothing_happens(env: Env, body: dict[str, Any]) -> None:
    env.seed(course("7"))
    response = env.client.post(URL, json=body)
    assert response.status_code == 400
    assert "confirmed" in response.json()["detail"]
    assert env.moodle.requests == [] and env.downloads.latest(KEY) is None


@pytest.mark.parametrize("value", ["true", 1, "yes", None, {}])
def test_only_a_json_true_confirms(env: Env, value: object) -> None:
    env.seed(course("7"))
    assert env.client.post(URL, json={"confirm": value}).status_code in (400, 422)
    assert env.client.post(URL, json={"confirm": True, "again": "yes"}).status_code == 422
    assert env.moodle.requests == [] and env.downloads.latest(KEY) is None


def test_download_then_list(env: Env) -> None:
    env.seed(course("7"))
    response = env.start()
    assert response.status_code == 202
    job = response.json()["job"]
    assert job["course_key"] == KEY and job["state"] in ("running", "done")
    env.downloads.wait()
    got = env.client.get(URL).json()
    assert got["job"]["state"] == "done"
    assert (got["job"]["opened"], got["job"]["downloaded"]) == (4, 3)
    assert got["job"]["started_at"] == "2030-10-09T10:00:00+02:00"
    files = got["courses"][0]["files"]
    assert [(f["path"], f["activity"], f["size"], f["on_disk"]) for f in files] == [
        ("Folie 1.pdf", "Folie 1", 12, True),
        ("Übungen/Blatt 1.pdf", "Übungen", 12, True),
        ("Übungen/Lösungen/Blatt 1 Lösung.pdf", "Übungen", 12, True),
    ]
    (env.base / "2030W" / "Drachenkunde 1 (VL+UE)" / "Folie 1.pdf").unlink()
    assert env.client.get(URL).json()["courses"][0]["files"][0]["on_disk"] is False


def test_again_is_passed_on(env: Env) -> None:
    env.seed(course("7"))
    env.start()
    env.downloads.wait()
    env.moodle.views.clear()
    env.start(again=True)
    env.downloads.wait()
    assert env.moodle.views == ["resource:11", "folder:12", "resource:13", "folder:14"]
    assert env.client.get(URL).json()["job"]["unchanged"] == 3


def test_one_download_at_a_time(env: Env) -> None:
    import threading

    env.seed(course("7"), course("8", moodle_course_id=7, lva_nrs=["999.999"]))
    release = threading.Event()
    env.moodle.on_view = lambda _: release.wait(10)
    assert env.start().status_code == 202
    other = "/api/courses/2030W-999.999/files"
    busy = env.client.post(other, json={"confirm": True})
    assert busy.status_code == 409 and KEY in busy.json()["detail"]
    assert env.client.get(other).json()["busy_with"] == KEY
    assert env.client.get(URL).json()["busy_with"] is None  # it is this course's own job
    assert env.client.post("/api/files/stop", json={}).status_code == 204
    release.set()
    env.downloads.wait()
    job = env.client.get(URL).json()["job"]
    assert job["state"] == "stopped" and job["error"] == "Stopped by you."
    assert env.client.post("/api/files/stop", json={}).status_code == 204  # nothing running: fine


def test_a_renamed_course_still_lists_its_files(env: Env) -> None:
    env.seed(course("7"))
    env.start()
    env.downloads.wait()
    with Session(env.engine) as s:
        row = s.exec(select(Course)).one()
        row.name = "Drachenkunde 1 neu"
        s.add(row)
        s.commit()
    files = env.client.get(URL).json()["courses"][0]["files"]
    assert files[0]["path"] == "2030W/Drachenkunde 1 (VL+UE)/Folie 1.pdf"
    assert files[0]["on_disk"] is True


def test_the_real_client_may_open_file_pages(tmp_path: Path) -> None:
    r = runner(tmp_path, FakeConnector(SyncResult()))
    rt = Runtime(r.engine, r, Settings(scheduler=False, files_dir=tmp_path / "U"))
    downloads = default_downloads(rt)
    with downloads.client() as http:
        assert http.activity_views is True
    assert downloads.base() == tmp_path / "U"


def test_no_other_client_may(tmp_path: Path) -> None:
    from backend.core.http import PoliteClient

    with PoliteClient() as http:
        assert http.activity_views is False


# -- migration ------------------------------------------------------------------------------


def test_v3_database_gains_the_table_and_keeps_its_data(tmp_path: Path) -> None:
    db = tmp_path / "jku-hub.sqlite3"
    engine = make_engine(db)
    with Session(engine) as s:
        s.add(
            Deadline(
                source="moodle",
                source_id="5",
                first_seen_at=NOW,
                updated_at=NOW,
                content_hash="h",
                title="Mine",
                due=NOW,
                done=True,
            )
        )
        s.commit()
    engine.dispose()
    with closing(sqlite3.connect(db)) as c:  # make it look like a version 3 database
        c.execute("DROP TABLE downloadedfile")
        c.execute("UPDATE appstate SET value='3' WHERE key='schema_version'")
        c.commit()

    engine = make_engine(db)
    with Session(engine) as s:
        assert s.exec(select(Deadline)).one().done is True
        assert s.exec(select(DownloadedFile)).all() == []
    engine.dispose()
    (backup,) = tmp_path.glob("*.v3-*.bak.sqlite3")
    with closing(sqlite3.connect(backup)) as c:
        assert c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone() == (
            "3",
        )
    with closing(sqlite3.connect(db)) as c:
        assert c.execute("SELECT value FROM appstate WHERE key='schema_version'").fetchone() == (
            str(SCHEMA_VERSION),
        )

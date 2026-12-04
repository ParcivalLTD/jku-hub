"""The course download job (backend/files/job.py) against a made-up Moodle. No network."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlmodel import Session, select

from backend.core.db import make_engine
from backend.core.models import DownloadedFile
from backend.files.job import Downloads, Job, MoodleCourse
from tests.files.fake_moodle import ROOT, FakeMoodle

NOW = datetime(2030, 10, 9, 8, 0, tzinfo=UTC)
COURSE = MoodleCourse(7, "Drachenkunde 1 (VL+UE)", "2030W")


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path / "data"))
    yield


class Env:
    def __init__(self, tmp_path: Path) -> None:
        self.base = tmp_path / "Uni"
        self.engine = make_engine(tmp_path / "t.sqlite3")
        self.moodle = FakeMoodle()
        self.downloads = Downloads(
            self.engine, lambda: self.base, self.moodle.client, now=lambda: NOW
        )
        self.course_dir = self.base / "2030W" / "Drachenkunde 1 (VL+UE)"

    def run(self, again: bool = False, courses: list[MoodleCourse] | None = None) -> Job:
        job = self.downloads.start("2030W-123.456", courses or [COURSE], again)
        self.downloads.wait()
        return job

    def rows(self) -> list[DownloadedFile]:
        with Session(self.engine) as s:
            return list(s.exec(select(DownloadedFile).order_by(DownloadedFile.local_path)).all())

    def files(self) -> dict[str, bytes]:
        return {
            p.relative_to(self.course_dir).as_posix(): p.read_bytes()
            for p in sorted(self.course_dir.rglob("*"))
            if p.is_file()
        }


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


def test_first_download(env: Env) -> None:
    job = env.run()
    assert job.state == "done", job.error
    assert env.files() == {
        "Folie 1.pdf": b"%PDF folie 1",
        "Übungen/Blatt 1.pdf": b"%PDF blatt 1",
        "Übungen/Lösungen/Blatt 1 Lösung.pdf": b"%PDF loesung",
    }
    # each resource and folder page once; never the quiz, the hidden resource or the course page
    assert env.moodle.views == ["resource:11", "folder:12", "resource:13", "folder:14"]
    assert not any("/course/view.php" in r or "/mod/quiz/" in r for r in env.moodle.requests)
    assert (job.opened, job.downloaded, job.unchanged) == (4, 3, 0)
    assert job.problems == [
        "Verschollen: no file behind it",
        "Inline-Ordner: shown on the course page itself; its files were not fetched",
    ]
    assert [r.local_path for r in env.rows()] == [
        "2030W/Drachenkunde 1 (VL+UE)/Folie 1.pdf",
        "2030W/Drachenkunde 1 (VL+UE)/Übungen/Blatt 1.pdf",
        "2030W/Drachenkunde 1 (VL+UE)/Übungen/Lösungen/Blatt 1 Lösung.pdf",
    ]
    assert job.current is None and job.finished_at == NOW


def test_second_run_opens_only_what_was_never_downloaded(env: Env) -> None:
    env.run()
    env.moodle.views.clear()
    job = env.run()
    assert env.moodle.views == ["resource:13", "folder:14"]  # the two that gave no file
    assert (job.downloaded, job.unchanged) == (0, 0)


def test_again_reports_unchanged_files(env: Env) -> None:
    env.run()
    job = env.run(again=True)
    assert (job.downloaded, job.unchanged) == (0, 3)
    assert len(env.rows()) == 3


def test_changed_in_moodle_replaces_an_untouched_copy(env: Env) -> None:
    env.run()
    env.moodle.files["/99/mod_resource/content/3/Folie%201.pdf"] = b"%PDF folie 1 v2"
    job = env.run(again=True)
    assert job.downloaded == 1
    assert env.files()["Folie 1.pdf"] == b"%PDF folie 1 v2"
    assert "Folie 1 (2).pdf" not in env.files()


def test_a_copy_changed_here_is_never_overwritten(env: Env) -> None:
    env.run()
    (env.course_dir / "Folie 1.pdf").write_bytes(b"my notes")
    env.moodle.files["/99/mod_resource/content/3/Folie%201.pdf"] = b"%PDF folie 1 v2"
    env.run(again=True)
    assert env.files()["Folie 1.pdf"] == b"my notes"
    assert env.files()["Folie 1 (2).pdf"] == b"%PDF folie 1 v2"


def test_a_deleted_copy_comes_back_with_again(env: Env) -> None:
    env.run()
    (env.course_dir / "Folie 1.pdf").unlink()
    env.moodle.files["/99/mod_resource/content/3/Folie%201.pdf"] = b"%PDF v3"
    env.run(again=True)
    assert env.files()["Folie 1.pdf"] == b"%PDF v3"


def test_same_file_name_from_two_resources(env: Env) -> None:
    env.moodle.activities.insert(1, {**env.moodle.activities[0], "id": 17, "name": "Folie 1 neu"})
    env.moodle.resources[17] = "/97/mod_resource/content/1/Folie%201.pdf"
    env.moodle.files["/97/mod_resource/content/1/Folie%201.pdf"] = b"%PDF other"
    env.run()
    assert env.files()["Folie 1.pdf"] == b"%PDF folie 1"
    assert env.files()["Folie 1 (2).pdf"] == b"%PDF other"


def test_an_existing_file_of_the_owner_is_kept(env: Env) -> None:
    env.course_dir.mkdir(parents=True)
    (env.course_dir / "Folie 1.pdf").write_bytes(b"mine")
    env.run()
    assert env.files()["Folie 1.pdf"] == b"mine"
    assert env.files()["Folie 1 (2).pdf"] == b"%PDF folie 1"


def test_expired_session_opens_no_page(env: Env) -> None:
    env.moodle.logged_in = False
    job = env.run()
    assert job.state == "failed"
    assert job.error is not None and job.error.startswith("JKU login needed")
    assert env.moodle.views == []
    assert not env.base.exists() or not any(env.base.rglob("*.pdf"))


def test_redirect_to_the_login_fails_the_job(env: Env) -> None:
    env.moodle.resources[11] = None
    original = env.moodle.handle

    def to_idp(request: httpx.Request) -> httpx.Response:
        response = original(request)
        if "/mod/resource/view.php" in str(request.url):
            response.status_code = 302
            response.headers["location"] = (
                "https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO"
            )
        return response

    env.moodle.handle = to_idp  # type: ignore[method-assign]
    job = env.run()
    assert job.state == "failed" and "login" in (job.error or "")


def test_stop_after_the_current_item(env: Env) -> None:
    def stop_on_first(view: str) -> None:
        env.downloads.stop()

    env.moodle.on_view = stop_on_first
    job = env.run()
    assert job.state == "stopped"
    assert env.moodle.views == ["resource:11"]
    assert env.files() == {"Folie 1.pdf": b"%PDF folie 1"}  # the current item is finished


def test_a_resource_leading_elsewhere_is_refused(env: Env) -> None:
    env.moodle.resources[11] = None
    original = env.moodle.handle

    def elsewhere(request: httpx.Request) -> httpx.Response:
        response = original(request)
        if "id=11" in str(request.url):
            response.status_code = 303
            response.headers["location"] = "https://evil.example/file.pdf"
        return response

    env.moodle.handle = elsewhere  # type: ignore[method-assign]
    job = env.run()
    assert job.state == "done"
    assert any(p.startswith("Folie 1:") and "allow-list" in p for p in job.problems)
    assert "Folie 1.pdf" not in env.files()


def test_names_cannot_leave_the_course_folder(env: Env) -> None:
    traversal = "/99/mod_resource/content/3/..%2F..%2F..%2Fevil.txt"
    env.moodle.resources[11] = traversal
    env.moodle.files[traversal] = b"x"
    sneaky = "/98/mod_folder/content/0/%2E%2E/%2E%2E/CON.txt"
    env.moodle.folders[12] = [sneaky]
    env.moodle.files[sneaky] = b"y"
    job = env.run()
    assert any("Folie 1:" in p and "path traversal" in p for p in job.problems)
    everything = [p for p in env.base.parent.rglob("*") if p.is_file()]
    assert not any(p.read_bytes() == b"x" for p in everything)
    assert env.files() == {"Übungen/_/_/_CON.txt": b"y"}  # every segment cleaned, still inside


def test_odd_characters_in_names(env: Env) -> None:
    odd = "/99/mod_resource/content/3/%E2%80%AEfdp.exe%3A%22%3C%3E%7C.pdf"
    env.moodle.resources[11] = odd
    env.moodle.files[odd] = b"z"
    env.run()
    assert env.files()["fdp.exe_____.pdf"] == b"z"  # no text-direction trick, no reserved chars


def test_no_temporary_files_are_left(env: Env) -> None:
    env.moodle.files.pop("/98/mod_folder/content/0/Blatt%201.pdf")  # 404 for one folder file
    job = env.run()
    assert any("Blatt 1.pdf: Moodle answered HTTP 404" in p for p in job.problems)
    assert not list(env.base.rglob("*.part"))


def test_too_large_files_are_skipped(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("backend.files.job.MAX_FILE_BYTES", 5)
    job = env.run()
    assert job.downloaded == 0
    assert any("larger than" in p for p in job.problems)
    assert not list(env.base.rglob("*.part")) and not list(env.base.rglob("*.pdf"))


def test_moodle_down_fails_the_job_without_hammering(env: Env) -> None:
    original = env.moodle.handle

    def down(request: httpx.Request) -> httpx.Response:
        if "/pluginfile.php/" in str(request.url):
            return httpx.Response(503)
        return original(request)

    env.moodle.handle = down  # type: ignore[method-assign]
    job = env.run()
    assert job.state == "failed" and (job.error or "").startswith("Moodle is not reachable")
    assert env.moodle.views == ["resource:11"]  # stopped at the first failure


def test_only_one_download_at_a_time(env: Env) -> None:
    import threading

    from backend.files.job import Busy

    release = threading.Event()
    env.moodle.on_view = lambda _: release.wait(10)
    env.downloads.start("2030W-123.456", [COURSE], False)
    with pytest.raises(Busy):
        env.downloads.start("2030W-999.999", [COURSE], False)
    assert env.downloads.busy_with() == "2030W-123.456"
    release.set()
    env.downloads.wait()
    assert env.downloads.busy_with() is None


def test_root_is_moodle() -> None:
    assert ROOT == "https://moodle.jku.at"


def test_a_renamed_course_gets_its_new_folder(env: Env) -> None:
    env.run()
    renamed = MoodleCourse(7, "Drachenkunde 1 neu", "2030W")
    env.moodle.files["/99/mod_resource/content/3/Folie%201.pdf"] = b"%PDF folie 1 v2"
    job = env.run(again=True, courses=[renamed])
    assert job.problems[:1] != ["Folie 1: the file would leave the course folder"]
    assert (env.base / "2030W" / "Drachenkunde 1 neu" / "Folie 1.pdf").read_bytes() == (
        b"%PDF folie 1 v2"
    )
    assert env.files()["Folie 1.pdf"] == b"%PDF folie 1"  # the old folder is left alone
    assert (job.downloaded, job.unchanged) == (1, 2)


def test_save_refuses_paths_outside_the_course_folder(env: Env) -> None:
    from backend.core.http import Downloaded
    from backend.files.store import Store

    with Session(env.engine) as s:
        store = Store(s, env.base)
        folder = store.course_dir("2030W", "Drachenkunde 1 (VL+UE)")
        for wanted in (folder / ".." / "x.pdf", folder.parent / "x.pdf", env.base / "x.pdf"):
            tmp = store.temp_file(folder)
            tmp.write_bytes(b"x")
            with pytest.raises(OSError, match="leave the course folder"):
                store.save(
                    tmp,
                    Downloaded("u", 200, "", 1, "h"),
                    course_dir=folder,
                    wanted=wanted,
                    moodle_course_id=7,
                    cmid=11,
                    activity="a",
                    remote_path="",
                    now=NOW,
                )
            assert not tmp.exists()
    assert not any(p.name == "x.pdf" for p in env.base.rglob("*"))
    assert env.rows() == []

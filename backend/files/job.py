"""One course download at a time, in a background thread, only when the owner confirmed it."""

from __future__ import annotations

import itertools
import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from backend.connectors.base import AuthRequired, SourceChanged, Unavailable
from backend.core.http import PoliteClient, TooLarge
from backend.core.models import DownloadedFile
from backend.core.policy import ForbiddenRequest
from backend.files import moodle
from backend.files.names import segment
from backend.files.store import Store

log = logging.getLogger(__name__)
MAX_FILE_BYTES = 1024 * 1024 * 1024
MAX_PROBLEMS = 50
_ids = itertools.count(1)


class Busy(Exception):
    """Another download is running."""


@dataclass(frozen=True, slots=True)
class MoodleCourse:
    moodle_course_id: int
    name: str
    term: str | None


@dataclass
class Job:
    course_key: str
    started_at: datetime
    id: int = field(default_factory=lambda: next(_ids))
    state: str = "running"  # running | done | stopped | failed
    finished_at: datetime | None = None
    opened: int = 0
    downloaded: int = 0
    unchanged: int = 0
    current: str | None = None
    problems: list[str] = field(default_factory=list)
    error: str | None = None
    stop: threading.Event = field(default_factory=threading.Event, repr=False)

    def problem(self, text: str) -> None:
        if len(self.problems) < MAX_PROBLEMS:
            self.problems.append(text)

    def to_json(self, iso: Callable[[datetime | None], str | None]) -> dict[str, Any]:
        return {
            "id": self.id,
            "course_key": self.course_key,
            "state": self.state,
            "started_at": iso(self.started_at),
            "finished_at": iso(self.finished_at),
            "opened": self.opened,
            "downloaded": self.downloaded,
            "unchanged": self.unchanged,
            "current": self.current,
            "problems": list(self.problems),
            "error": self.error,
        }


class Stopped(Exception):
    pass


class Downloads:
    def __init__(
        self,
        engine: Engine,
        base: Callable[[], Path],
        client: Callable[[], PoliteClient],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        wwwroot: str = moodle.WWWROOT,
    ) -> None:
        self.engine = engine
        self.base = base
        self.client = client
        self.now = now
        self.wwwroot = wwwroot
        self._lock = threading.Lock()
        self._running: Job | None = None
        self._latest: dict[str, Job] = {}
        self._thread: threading.Thread | None = None

    # -- public ---------------------------------------------------------------------------------

    def start(self, course_key: str, courses: Sequence[MoodleCourse], again: bool) -> Job:
        with self._lock:
            if self._running is not None:
                raise Busy(self._running.course_key)
            job = Job(course_key, self.now())
            self._running = job
            self._latest[course_key] = job
        self._thread = threading.Thread(
            target=self._run, args=(job, list(courses), again), name="moodle-files", daemon=True
        )
        self._thread.start()
        return job

    def stop(self) -> None:
        with self._lock:
            if self._running is not None:
                self._running.stop.set()

    def latest(self, course_key: str) -> Job | None:
        return self._latest.get(course_key)

    def busy_with(self) -> str | None:
        running = self._running
        return running.course_key if running else None

    def wait(self, timeout: float = 30.0) -> None:
        """Tests: wait for the running job's thread."""
        if self._thread is not None:
            self._thread.join(timeout)

    # -- the job ----------------------------------------------------------------------------

    def _run(self, job: Job, courses: list[MoodleCourse], again: bool) -> None:
        try:
            with self.client() as http, Session(self.engine) as s:
                store = Store(s, self.base())
                for course in courses:
                    self._course(http, store, job, course, again)
            job.state = "done"
        except Stopped:
            job.state, job.error = "stopped", "Stopped by you."
        except AuthRequired:
            job.state = "failed"
            job.error = "JKU login needed: log in again, then start the download again."
        except Unavailable as exc:
            job.state, job.error = "failed", f"Moodle is not reachable: {exc}"
        except SourceChanged as exc:
            job.state, job.error = "failed", f"Moodle answered in an unexpected way: {exc}"
        except Exception:
            log.exception("file download failed")
            job.state, job.error = "failed", "Internal error (details in the server log)."
        finally:
            job.current = None
            job.finished_at = self.now()
            with self._lock:
                self._running = None

    def _course(
        self, http: PoliteClient, store: Store, job: Job, course: MoodleCourse, again: bool
    ) -> None:
        state = moodle.course_state(http, course.moodle_course_id, self.wwwroot)
        folder = store.course_dir(course.term, course.name)
        done = set(
            store.s.exec(
                select(DownloadedFile.cmid).where(
                    col(DownloadedFile.moodle_course_id) == course.moodle_course_id
                )
            ).all()
        )
        for item in moodle.items(state):
            if job.stop.is_set():
                raise Stopped
            if item.cmid in done and not again:
                continue
            job.current = item.name
            try:
                if item.module == "resource":
                    self._resource(http, store, job, course, folder, item)
                else:
                    self._folder(http, store, job, course, folder, item)
            except (ForbiddenRequest, TooLarge, OSError) as exc:
                job.problem(f"{item.name}: {exc}")

    def _fetch(
        self, http: PoliteClient, store: Store, folder: Path, url: str, endpoint: str
    ) -> tuple[Path, Any]:
        tmp = store.temp_file(folder)
        try:
            got = http.download(
                url, tmp, connector=moodle.CONNECTOR, endpoint=endpoint, max_bytes=MAX_FILE_BYTES
            )
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        return tmp, got

    def _resource(
        self,
        http: PoliteClient,
        store: Store,
        job: Job,
        course: MoodleCourse,
        folder: Path,
        item: moodle.Item,
    ) -> None:
        tmp, got = self._fetch(
            http, store, folder, moodle.resource_url(item.cmid, self.wwwroot), "resource"
        )
        job.opened += 1
        name = moodle.resource_file_name(got.url, self.wwwroot) if got.status == 200 else None
        if name is None:
            tmp.unlink(missing_ok=True)
            reason = (
                f"Moodle answered HTTP {got.status}" if got.status != 200 else "no file behind it"
            )
            job.problem(f"{item.name}: {reason}")
            return
        self._count(
            job,
            store.save(
                tmp,
                got,
                course_dir=folder,
                wanted=folder / segment(name),
                moodle_course_id=course.moodle_course_id,
                cmid=item.cmid,
                activity=item.name,
                remote_path="",
                now=self.now(),
            ),
        )

    def _folder(
        self,
        http: PoliteClient,
        store: Store,
        job: Job,
        course: MoodleCourse,
        folder: Path,
        item: moodle.Item,
    ) -> None:
        url = moodle.folder_url(item.cmid, self.wwwroot)
        page = http.request(
            "GET", url, connector=moodle.CONNECTOR, endpoint="folder", follow_redirects=False
        )
        job.opened += 1
        if page.is_redirect:
            job.problem(f"{item.name}: shown on the course page itself; its files were not fetched")
            return
        if page.status_code != 200:
            job.problem(f"{item.name}: Moodle answered HTTP {page.status_code}")
            return
        links = moodle.folder_files(page.text, url, self.wwwroot)
        if not links:
            job.problem(f"{item.name}: no files found in this folder")
            return
        inner = folder / segment(item.name, "Folder")
        for link, parts in links:
            if job.stop.is_set():
                raise Stopped
            label = "/".join(parts)
            job.current = f"{item.name}: {label}"
            try:
                tmp, got = self._fetch(http, store, folder, link, "folder-file")
                if got.status != 200:
                    tmp.unlink(missing_ok=True)
                    job.problem(f"{item.name}/{label}: Moodle answered HTTP {got.status}")
                    continue
                wanted = inner.joinpath(*(segment(p) for p in parts))
                self._count(
                    job,
                    store.save(
                        tmp,
                        got,
                        course_dir=folder,
                        wanted=wanted,
                        moodle_course_id=course.moodle_course_id,
                        cmid=item.cmid,
                        activity=item.name,
                        remote_path=label,
                        now=self.now(),
                    ),
                )
            except (ForbiddenRequest, TooLarge, OSError) as exc:
                job.problem(f"{item.name}/{label}: {exc}")

    @staticmethod
    def _count(job: Job, outcome: str) -> None:
        if outcome == "downloaded":
            job.downloaded += 1
        else:
            job.unchanged += 1

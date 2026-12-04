"""Moodle file downloads per course (docs/api.md, "Moodle file downloads")."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import Body, FastAPI, HTTPException, Response
from pydantic import BaseModel, StrictBool
from sqlmodel import Session, col, select

from backend.api.serialize import COURSE_KEY, course_key, iso
from backend.core.models import Course, DownloadedFile
from backend.files.job import Busy, Downloads, MoodleCourse
from backend.files.store import Store

if TYPE_CHECKING:
    from backend.api.app import Runtime


class DownloadBody(BaseModel):
    # only a JSON true confirms ("yes", 1 or "true" do not)
    confirm: StrictBool = False
    again: StrictBool = False


def moodle_courses(s: Session, key: str) -> list[Course]:
    """The Moodle courses (from Moodle's own course list) that belong to a course key."""
    rows = s.exec(
        select(Course).where(
            col(Course.removed_at).is_(None),
            col(Course.moodle_course_id).is_not(None),
            Course.source != "myjku",
        )
    ).all()
    found = [c for c in rows if any(course_key(c.term, nr) == key for nr in c.lva_nrs or [])]
    unique = {c.moodle_course_id: c for c in found}
    return sorted(unique.values(), key=lambda c: c.name)


def register(app: FastAPI, rt: Runtime, auth: list[Any], downloads: Downloads) -> None:
    def courses_of(s: Session, key: str) -> list[Course]:
        if not COURSE_KEY.fullmatch(key):
            raise HTTPException(404, "no such course")
        return moodle_courses(s, key)

    @app.get("/api/courses/{key}/files", dependencies=auth)
    def files(key: str) -> dict[str, Any]:
        base = rt.settings.files_dir
        with Session(rt.engine) as s:
            store = Store(s, base)
            out = []
            for c in courses_of(s, key):
                assert c.moodle_course_id is not None
                folder = store.course_dir(c.term, c.name)
                prefix = folder.relative_to(base).as_posix()
                rows = s.exec(
                    select(DownloadedFile)
                    .where(DownloadedFile.moodle_course_id == c.moodle_course_id)
                    .order_by(col(DownloadedFile.local_path))
                ).all()
                out.append(
                    {
                        "moodle_course_id": c.moodle_course_id,
                        "name": c.name,
                        "folder": str(folder),
                        "files": [
                            {
                                "path": _inside(r.local_path, prefix),
                                "activity": r.activity,
                                "size": r.size,
                                "downloaded_at": iso(r.downloaded_at),
                                "on_disk": (base / PurePosixPath(r.local_path)).is_file(),
                            }
                            for r in rows
                        ],
                    }
                )
        job = downloads.latest(key)
        busy = downloads.busy_with()
        return {
            "courses": out,
            "job": job.to_json(iso) if job else None,
            "busy_with": busy if busy != key else None,
        }

    @app.post("/api/courses/{key}/files", status_code=202, dependencies=auth)
    def start(key: str, body: Annotated[DownloadBody, Body()]) -> dict[str, Any]:
        if body.confirm is not True:
            raise HTTPException(400, "the download must be confirmed first")
        with Session(rt.engine) as s:
            found = [
                MoodleCourse(c.moodle_course_id, c.name, c.term)
                for c in courses_of(s, key)
                if c.moodle_course_id is not None
            ]
        if not found:
            raise HTTPException(404, "this course has no Moodle course")
        try:
            job = downloads.start(key, found, body.again)
        except Busy as exc:
            raise HTTPException(409, f"a download is already running ({exc})") from None
        return {"job": job.to_json(iso)}

    @app.post("/api/files/stop", status_code=204, dependencies=auth)
    def stop() -> Response:
        downloads.stop()
        return Response(status_code=204)


def _inside(local_path: str, prefix: str) -> str:
    """The path inside the course folder (the whole path if the course was renamed since)."""
    path = PurePosixPath(local_path)
    try:
        return path.relative_to(prefix).as_posix()
    except ValueError:
        return path.as_posix()

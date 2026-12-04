"""Where downloaded files go, and the record of what was saved (table ``DownloadedFile``).

A file is first written to a hidden temporary file in its course folder, then moved into place.
A copy that was changed on this computer is never overwritten: the new version is saved next to
it as ``name (2).ext``.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime
from pathlib import Path, PurePosixPath

from sqlmodel import Session, select

from backend.core.http import Downloaded
from backend.core.models import DownloadedFile, to_db
from backend.files.names import free, segment


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Store:
    def __init__(self, session: Session, base: Path) -> None:
        self.s = session
        self.base = base

    def course_dir(self, term: str | None, name: str) -> Path:
        return self.base / segment(term or "Other") / segment(name, "Moodle course")

    def temp_file(self, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f".jkuhub-{secrets.token_hex(8)}.part"

    def record(self, cmid: int, remote_path: str) -> DownloadedFile | None:
        query = select(DownloadedFile).where(
            DownloadedFile.cmid == cmid, DownloadedFile.remote_path == remote_path
        )
        return self.s.exec(query).first()

    def save(
        self,
        tmp: Path,
        got: Downloaded,
        *,
        course_dir: Path,
        wanted: Path,
        moodle_course_id: int,
        cmid: int,
        activity: str,
        remote_path: str,
        now: datetime,
    ) -> str:
        """Move ``tmp`` into place. Returns "downloaded" or "unchanged" (``tmp`` removed)."""
        inside = course_dir.resolve()
        if not wanted.resolve().is_relative_to(inside):
            tmp.unlink(missing_ok=True)
            raise OSError("the file name would leave the course folder")
        row = self.record(cmid, remote_path)
        target = wanted
        if row is not None:
            current = self.base / PurePosixPath(row.local_path)
            if current.is_file():
                local = sha256_of(current)
                if got.sha256 in (row.sha256, local):
                    tmp.unlink(missing_ok=True)  # Moodle has nothing new (or the same as here)
                    return "unchanged"
                if not current.resolve().is_relative_to(inside):
                    target = free(wanted)  # the course was renamed since: use its new folder
                elif local == row.sha256:
                    target = current  # untouched here: replace it in place
                else:
                    target = free(current)  # changed here: keep it, save next to it
            else:
                target = free(wanted)
        else:
            target = free(wanted)
        if not target.resolve().is_relative_to(inside):
            tmp.unlink(missing_ok=True)
            raise OSError("the file would leave the course folder")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(tmp, target)
        except PermissionError:
            # e.g. open in a PDF viewer on Windows: keep that one, save the new one next to it
            target = free(target)
            os.replace(tmp, target)
        relative = target.relative_to(self.base).as_posix()
        if row is None:
            row = DownloadedFile(
                moodle_course_id=moodle_course_id,
                cmid=cmid,
                activity=activity,
                remote_path=remote_path,
                local_path=relative,
                size=got.size,
                sha256=got.sha256,
                downloaded_at=to_db(now),
            )
        else:
            row.activity, row.local_path = activity, relative
            row.size, row.sha256, row.downloaded_at = got.size, got.sha256, to_db(now)
        self.s.add(row)
        self.s.commit()
        return "downloaded"

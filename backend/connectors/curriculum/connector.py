"""The owner's curriculum version from the public Studienhandbuch (no login)."""

from __future__ import annotations

import re

from backend.connectors.base import Fact, SourceChanged, SyncContext, SyncResult, Unavailable
from backend.connectors.curriculum.parse import parse_curriculum, version_page_id
from backend.connectors.myjku.parse import Study

BASE = "https://studienhandbuch.jku.at/curr"


def _digits(code: str | None) -> str:
    return re.sub(r"\D", "", code or "")


def same_programme(page_code: str | None, study_code: str) -> bool:
    """myJKU gives only the last part ("521") of the code on the page ("UK 033/521")."""
    study = _digits(study_code)
    return len(study) >= 3 and _digits(page_code).endswith(study)


class CurriculumConnector:
    name = "curriculum"
    label = "Studienhandbuch (curriculum)"
    needs_session = False
    interval_s = 24 * 3600  # one or two requests a day

    def __init__(self, page_id: int) -> None:
        self.page_id = page_id

    def sync(self, ctx: SyncContext) -> SyncResult:
        stored = ctx.facts.get("myjku:study")
        if stored is None:
            raise Unavailable("waiting for myJKU to tell which curriculum version applies")
        study = Study.from_json(stored)
        html = self._page(ctx, self.page_id)
        page_id = version_page_id(html, study.version_term)
        if page_id is None:
            raise SourceChanged(
                f"the Studienhandbuch page {self.page_id} does not list version {study.version_term}"
            )
        if page_id != self.page_id:
            html = self._page(ctx, page_id)
        curriculum = parse_curriculum(html)
        if not same_programme(curriculum.code, study.study_code):
            raise SourceChanged("the configured Studienhandbuch page is for another programme")
        if curriculum.term != study.version_term:
            raise SourceChanged("the Studienhandbuch returned another curriculum version")
        return SyncResult(facts=[Fact("curriculum", curriculum.to_json())])

    def _page(self, ctx: SyncContext, page_id: int) -> str:
        response = ctx.http.get(f"{BASE}/{page_id}", connector=self.name, endpoint="page")
        if response.status_code != 200:
            raise SourceChanged(f"Studienhandbuch page {page_id}: HTTP {response.status_code}")
        return response.text

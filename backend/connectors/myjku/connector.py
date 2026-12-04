"""myJKU: grades, this term's courses, exams, study programme, StEOP and term dates (JSON)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.connectors.base import (
    AuthRequired,
    Fact,
    SnapshotScope,
    SourceChanged,
    SyncContext,
    SyncResult,
    Unavailable,
)
from backend.connectors.myjku import parse

BASE = "https://my.jku.at/api2"


class MyJkuConnector:
    name = "myjku"
    label = "myJKU (grades, exams, courses)"
    needs_session = True
    interval_s = 2 * 3600

    def sync(self, ctx: SyncContext) -> SyncResult:
        result = SyncResult()
        # Without the term and the programme the rest cannot be interpreted: no partial result.
        term = parse.parse_term_info(self._get(ctx, "calendar/cockpit/termInfo"))
        study = parse.parse_studies(self._get(ctx, "student/studies"))
        result.facts.append(Fact("myjku:term", term.to_json()))
        result.facts.append(Fact("myjku:study", study.to_json()))

        def grades() -> None:
            result.items.extend(parse.parse_certificates(self._get(ctx, "student/certificates")))
            result.snapshots.append(SnapshotScope("grade", self.name))

        def courses() -> None:
            data = self._get(ctx, f"assignment/{term.term}")
            result.items.extend(parse.parse_assignments(data, term.term))
            result.snapshots.append(SnapshotScope("course", self.name, term=term.term))

        def exams() -> None:
            data = self._get(ctx, "exam/course", {"selected": "ASSIGNMENTS"})
            result.items.extend(parse.parse_exams(data))
            result.snapshots.append(SnapshotScope("exam", self.name, window_start=ctx.now))

        def steop() -> None:
            data = self._get(ctx, f"student/steop/{study.curriculum_id}")
            result.facts.append(Fact("myjku:steop", parse.parse_steop(data).to_json()))

        def term_dates() -> None:
            terms = parse.parse_terms(self._get(ctx, "student/availableTerms"))
            result.facts.append(Fact("myjku:terms", [t.to_json() for t in terms]))

        for label, part in (
            ("grades", grades),
            ("courses", courses),
            ("exams", exams),
            ("StEOP", steop),
            ("term dates", term_dates),
        ):
            self._part(ctx, result, label, part)
        return result

    @staticmethod
    def _part(ctx: SyncContext, result: SyncResult, label: str, part: Callable[[], None]) -> None:
        try:
            part()
        except AuthRequired:
            raise
        except (SourceChanged, Unavailable) as exc:
            # First sync: all or nothing. A later success would otherwise report old data as new.
            if ctx.since is None:
                raise
            result.warnings.append(f"{label}: {exc}")

    def _get(self, ctx: SyncContext, path: str, params: dict[str, Any] | None = None) -> Any:
        response = ctx.http.get(
            f"{BASE}/{path}", connector=self.name, endpoint=path.replace("/", "_"), params=params
        )
        if response.status_code != 200:
            raise SourceChanged(f"myJKU {path.split('/')[0]}: HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise SourceChanged(f"myJKU {path.split('/')[0]}: the answer is not JSON") from exc

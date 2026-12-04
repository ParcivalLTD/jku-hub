"""KUSSS timetable and exam dates from the tokenized iCal subscription (no session needed)."""

from __future__ import annotations

from backend.connectors import feeds
from backend.connectors.base import (
    EventItem,
    SnapshotScope,
    SourceChanged,
    SyncContext,
    SyncResult,
)
from backend.connectors.kusss.ical import parse_kusss_ics


class KusssIcalConnector:
    name = "kusss-ical"
    label = "KUSSS timetable (iCal)"
    needs_session = False
    interval_s = 6 * 3600

    def sync(self, ctx: SyncContext) -> SyncResult:
        urls = feeds.kusss_links(ctx.http)
        items: dict[str, EventItem] = {}
        for url in urls:
            response = ctx.http.get(url, connector=self.name, endpoint="feed")
            if response.status_code != 200 or not response.text.strip():
                raise SourceChanged(
                    "KUSSS did not accept the calendar link "
                    f"(HTTP {response.status_code}); it may have been deleted or renewed"
                )
            for item in parse_kusss_ics(response.text, source=self.name):
                items[item.source_id] = item
        if not items:
            raise SourceChanged("the KUSSS calendar contains no events at all")
        # The feed is complete for everything in the future, with no end date.
        scope = SnapshotScope(kind="event", source=self.name, window_start=ctx.now)
        result = SyncResult(items=list(items.values()), snapshots=[scope])
        expected = [i for i in items.values() if i.kind != "other"]
        unknown = [i for i in items.values() if i.kind == "other"]
        without_nr = [i for i in expected if i.lva_nr is None]
        # In November 2026 every entry was a course or exam with an LVA number.
        if len(without_nr) * 10 > len(expected):
            result.warnings.append(
                f"{len(without_nr)} of {len(expected)} KUSSS entries have no LVA number; "
                "KUSSS may have changed its title format"
            )
        if unknown:
            result.warnings.append(f"{len(unknown)} KUSSS entries of an unknown kind")
        return result

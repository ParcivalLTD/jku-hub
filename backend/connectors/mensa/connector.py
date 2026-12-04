"""Mensa menus from the public JSON that myJKU's own start page uses (no login)."""

from __future__ import annotations

from backend.connectors.base import Fact, SourceChanged, SyncContext, SyncResult
from backend.connectors.mensa.parse import parse_menus

URL = "https://menu.jku.at/api/menus"


class MensaConnector:
    name = "mensa"
    label = "Mensa menus"
    needs_session = False
    interval_s = 3 * 3600

    def sync(self, ctx: SyncContext) -> SyncResult:
        response = ctx.http.get(URL, connector=self.name, endpoint="menus")
        if response.status_code != 200:
            raise SourceChanged(f"Mensa menus: HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise SourceChanged("Mensa menus: the answer is not JSON") from exc
        return SyncResult(facts=[Fact("mensa", [r.to_json() for r in parse_menus(data)])])

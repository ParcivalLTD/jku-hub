"""GET https://menu.jku.at/api/menus (public JSON used by myJKU's start page).

First version, written quickly to make the app start again; dedicated tests are still missing.
"""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass
from typing import Any

from backend.connectors.base import SourceChanged

_TAG = re.compile(r"<[^>]*>")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _clean(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SourceChanged(f"Mensa menus: expected text, got {type(value).__name__}")
    text = " ".join(_CONTROL.sub(" ", html.unescape(_TAG.sub(" ", value))).split())
    return text or None


@dataclass(frozen=True, slots=True)
class Price:
    label: str | None
    price: float


@dataclass(frozen=True, slots=True)
class Dish:
    name: str
    sides: str | None
    prices: tuple[Price, ...]
    allergens: tuple[str, ...]
    category: str | None


@dataclass(frozen=True, slots=True)
class Group:
    name: str
    dishes: tuple[Dish, ...]


@dataclass(frozen=True, slots=True)
class Restaurant:
    name: str
    closed_reason: str | None
    groups: tuple[Group, ...]

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def _dish(raw: Any) -> Dish:
    if not isinstance(raw, dict):
        raise SourceChanged("Mensa menus: a dish is not an object")
    prices = []
    for p in raw.get("prices") or []:
        if not isinstance(p, dict) or not isinstance(p.get("price"), int | float):
            raise SourceChanged("Mensa menus: a price has no number")
        prices.append(Price(_clean(p.get("description")), float(p["price"])))
    allergens = []
    for a in raw.get("allergens") or []:
        if isinstance(a, dict):
            a = a.get("shortName") or a.get("code") or a.get("name")
        if a is not None:
            allergens.append(_clean(str(a)) or "")
    return Dish(
        name=_clean(raw.get("name")) or "(no name)",
        sides=_clean(raw.get("sides")),
        prices=tuple(prices),
        allergens=tuple(x for x in allergens if x),
        category=_clean(raw.get("category")),
    )


def parse_menus(data: object) -> list[Restaurant]:
    if not isinstance(data, list):
        raise SourceChanged("Mensa menus: expected a list of restaurants")
    out = []
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("restaurant"), dict):
            raise SourceChanged("Mensa menus: a restaurant entry has no 'restaurant'")
        groups: list[Group] = []
        for g in (entry.get("menu") or {}).get("restaurantMenuGroups") or []:
            dishes = tuple(_dish(d) for d in g.get("dishes") or [])
            groups.append(Group(_clean(g.get("name")) or "Menu", dishes))
        for m in entry.get("menuTypes") or []:
            grouped = (m.get("menu") or {}).get("groupedDishes") or {}
            dishes = tuple(_dish(d) for part in grouped.values() for d in part or [])
            groups.append(Group(_clean(m.get("menuTypeName")) or "Menu", dishes))
        out.append(
            Restaurant(
                name=_clean(entry["restaurant"].get("name")) or "Restaurant",
                closed_reason=_clean(entry.get("closedReason")),
                groups=tuple(g for g in groups if g.dishes),
            )
        )
    return out

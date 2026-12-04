"""Mensa menu parser (backend/connectors/mensa/parse.py) on made-up menu.jku.at data."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from backend.connectors.base import SourceChanged
from backend.connectors.mensa.parse import Price, parse_menus

FIXTURE = Path(__file__).parents[1] / "fixtures" / "mensa" / "menus.json"


def menus() -> list[dict[str, Any]]:
    """A fresh copy for every test, so that mutations do not leak between tests."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


# --- the two menu forms ----------------------------------------------------------------------


def test_restaurant_menu_groups_form_is_read() -> None:
    first, _ = parse_menus(menus())
    assert first.name == "Testmensa Nord & Bar"
    assert [g.name for g in first.groups] == ["Menü eins"]
    gulasch = first.groups[0].dishes[0]
    assert gulasch.name == "Gulaschsuppe scharf"
    assert gulasch.sides == "Brot & Butter"
    assert gulasch.category == "STARTER"
    assert gulasch.allergens == ("A", "G")


def test_menu_types_form_is_flattened_in_category_order() -> None:
    _, second = parse_menus(menus())
    assert second.name == "Testkantine Süd"
    (group,) = second.groups
    assert group.name == "Wochenkarte A"
    assert [d.name for d in group.dishes] == ["Erbsensuppe <3", "Käsespätzle"]
    assert [d.category for d in group.dishes] == ["STARTER", "MAIN_COURSE"]


def test_empty_groups_are_dropped() -> None:
    first, _ = parse_menus(menus())
    assert "Leer" not in [g.name for g in first.groups]


def test_no_menu_gives_no_groups() -> None:
    data = menus()
    data[0]["menu"]["restaurantMenuGroups"] = []
    first, _ = parse_menus(data)
    assert first.groups == ()


# --- prices ----------------------------------------------------------------------------------


def test_price_with_and_without_label() -> None:
    first, second = parse_menus(menus())
    gulasch, risotto = first.groups[0].dishes
    assert gulasch.prices == (Price(label="Studierende", price=4.5), Price(label=None, price=5.9))
    assert risotto.prices == (Price(label=None, price=3.2),)
    spaetzle = second.groups[0].dishes[1]
    assert spaetzle.prices == (Price(label="Mitarbeiter:innen", price=6.0),)


def test_price_without_label_is_serialised_as_null() -> None:
    first, _ = parse_menus(menus())
    assert first.to_json()["groups"][0]["dishes"][0]["prices"][1] == {"label": None, "price": 5.9}


# --- text cleaning ---------------------------------------------------------------------------


def test_tags_entities_control_characters_and_spacing_are_removed() -> None:
    first, second = parse_menus(menus())
    assert first.name == "Testmensa Nord & Bar"  # <b>, &amp;
    assert first.groups[0].name == "Menü eins"  # \x07 and <i> out, text kept
    assert first.groups[0].dishes[0].name == "Gulaschsuppe scharf"  # \x01 gone
    assert first.groups[0].dishes[1].name == "Kürbisrisotto mit Salbei"  # newlines, runs of spaces
    assert second.closed_reason == "Betriebsurlaub <bis 3. Jänner>"  # entities unescaped once


def test_missing_name_gets_a_placeholder() -> None:
    data = menus()
    dish = data[0]["menu"]["restaurantMenuGroups"][0]["dishes"][0]
    dish["name"] = None
    data[0]["menu"]["restaurantMenuGroups"][0]["name"] = None
    first, _ = parse_menus(data)
    assert first.groups[0].name == "Menu"
    assert first.groups[0].dishes[0].name == "(no name)"


def test_closed_reason_is_none_when_open() -> None:
    first, second = parse_menus(menus())
    assert first.closed_reason is None
    assert second.closed_reason == "Betriebsurlaub <bis 3. Jänner>"


def test_no_restaurants_gives_an_empty_list() -> None:
    assert parse_menus([]) == []


# --- wrong shapes raise SourceChanged --------------------------------------------------------


def _not_a_list(_: list[dict[str, Any]]) -> Any:
    return {"restaurant": {"name": "x"}}


def _no_data_at_all(_: list[dict[str, Any]]) -> Any:
    return None


def _entry_without_restaurant(data: list[dict[str, Any]]) -> Any:
    del data[0]["restaurant"]
    return data


def _restaurant_not_an_object(data: list[dict[str, Any]]) -> Any:
    data[0]["restaurant"] = "Testmensa"
    return data


def _dish_not_an_object(data: list[dict[str, Any]]) -> Any:
    data[0]["menu"]["restaurantMenuGroups"][0]["dishes"][0] = "Gulaschsuppe"
    return data


def _price_as_text(data: list[dict[str, Any]]) -> Any:
    data[0]["menu"]["restaurantMenuGroups"][0]["dishes"][0]["prices"][0]["price"] = "4.5"
    return data


def _name_is_a_number(data: list[dict[str, Any]]) -> Any:
    data[0]["restaurant"]["name"] = 123
    return data


def _menu_type_name_is_a_list(data: list[dict[str, Any]]) -> Any:
    data[1]["menuTypes"][0]["menuTypeName"] = ["Wochenkarte"]
    return data


@pytest.mark.parametrize(
    "mutate",
    [
        _not_a_list,
        _no_data_at_all,
        _entry_without_restaurant,
        _restaurant_not_an_object,
        _dish_not_an_object,
        _price_as_text,
        _name_is_a_number,
        _menu_type_name_is_a_list,
    ],
    ids=lambda f: f.__name__.lstrip("_"),
)
def test_wrong_types_raise_source_changed(mutate: Callable[[list[dict[str, Any]]], Any]) -> None:
    with pytest.raises(SourceChanged, match="Mensa menus"):
        parse_menus(mutate(menus()))

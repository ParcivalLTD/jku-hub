"""Room table: known rooms resolve exactly, everything else stays raw (no guessing)."""

from __future__ import annotations

import pytest

from backend.connectors.base import RoomInfo
from backend.core.rooms import BUILDINGS, LECTURE_HALLS, parse_room

PAGES = "https://www.jku.at/campus/der-jku-campus/gebaeude"

# The complete set of building pages linked from the public building index (2026-11-29). Spelled
# out here on purpose: a typo in the table or an invented slug must fail.
VERIFIED_PAGES = {
    f"{PAGES}/{slug}/"
    for slug in (
        "altenberger-strasse-aubrunnerweg",
        "bankengebaeude",
        "die-obelisk",
        "halbleiterphysik",
        "hauptbibliothek-library-learning-center",
        "hochschulfondsgebaeude",
        "hoersaalgebaeude",
        "hoersaaltrakt",
        "house-of-schools-1",
        "internationales-studentenzentrum-julius-raab",
        "juridicum",
        "kepler-hall",
        "keplergebaeude",
        "kopfgebaeude",
        "life-science-center",
        "life-science-park",
        "lit-open-innovation-center",
        "managementzentrum",
        "med-campus",
        "mikroelektronik",
        "petrinum",
        "physikgebaeude",
        "schloss-auhof",
        "science-park-1",
        "science-park-2",
        "science-park-3",
        "science-park-4",
        "science-park-5",
        "softwarepark-hagenberg",
        "technikum",
        "teichwerk",
        "tnf-turm-und-somnium",
        "uni-center-mensa",
        "zirkus-des-wissens",
    )
}


@pytest.mark.parametrize(
    ("raw", "code", "prefix", "name", "slug"),
    [
        ("K 034D", "K 034D", "K", "Keplergebäude", "keplergebaeude"),
        ("S2 053", "S2 053", "S2", "Science Park 2", "science-park-2"),
        ("MT 226/1", "MT 226/1", "MT", "Science Park 1", "science-park-1"),
        ("BA 9908", "BA 9908", "BA", "Bankengebäude", "bankengebaeude"),
        ("S3 Z17", "S3 Z17", "S3", "Science Park 3", "science-park-3"),
        ("KG 712", "KG 712", "KG", "Kopfgebäude", "kopfgebaeude"),
        ("T 405", "T 405", "T", "TNF-Turm", "tnf-turm-und-somnium"),
        ("TE 301", "TE 301", "TE", "Technikum", "technikum"),
        ("S 101", "S 101", "S", "Schloss Auhof", "schloss-auhof"),
        ("PE 001", "PE 001", "PE", "Petrinum", "petrinum"),
    ],
)
def test_room_codes(raw: str, code: str, prefix: str, name: str, slug: str) -> None:
    assert parse_room(raw) == RoomInfo(
        raw=raw,
        code=code,
        building_prefix=prefix,
        building_name=name,
        map_url=f"{PAGES}/{slug}/",
        alias=None,
    )


@pytest.mark.parametrize(
    ("raw", "code", "prefix", "name", "slug"),
    [
        ("HS 1", "K 041B", "K", "Keplergebäude", "keplergebaeude"),
        ("HS 9", "HG 001", "HG", "Hörsaalgebäude", "hoersaalgebaeude"),
        ("HS 16", "MZ 009A", "MZ", "Managementzentrum", "managementzentrum"),
        ("HS 18", "S3 Z17", "S3", "Science Park 3", "science-park-3"),
    ],
)
def test_lecture_hall_alias(raw: str, code: str, prefix: str, name: str, slug: str) -> None:
    assert parse_room(raw) == RoomInfo(
        raw=raw,
        code=code,
        building_prefix=prefix,
        building_name=name,
        map_url=f"{PAGES}/{slug}/",
        alias=raw,
    )


def test_lecture_hall_table_matches_the_published_one() -> None:
    """Typed a second time from the lecture-hall page, so a slip in the table is noticed."""
    assert LECTURE_HALLS == {
        1: "K 041B",
        **{2: "HT 182E", 3: "HT 180E", 4: "HT 179F", 5: "HT 175G", 6: "HT 174H", 7: "HT 172H"},
        8: "P 013",
        **{9: "HG 001", 10: "HG 101"},
        **{11: "T 005", 12: "T 006", 13: "T 007", 14: "T 008"},
        **{15: "MZ 001A", 16: "MZ 009A", 17: "MZ 001B"},
        **{18: "S3 Z17", 19: "S3 Z18"},
    }


def test_alias_and_room_code_resolve_to_the_same_place() -> None:
    for number, code in LECTURE_HALLS.items():
        by_alias = parse_room(f"HS {number}")
        by_code = parse_room(code)
        assert by_alias is not None and by_code is not None
        assert by_alias.code == by_code.code == code
        assert by_alias.map_url == by_code.map_url is not None


def test_every_map_url_is_a_verified_building_page() -> None:
    urls = {b.map_url for b in BUILDINGS.values()} - {None}
    assert urls <= VERIFIED_PAGES
    without_page = {prefix for prefix, b in BUILDINGS.items() if b.map_url is None}
    assert without_page == {"ESH", "KEP", "KHG"}


@pytest.mark.parametrize("raw", ["ESH 1", "KEP 3", "KHG 1"])
def test_residence_hall_rooms_have_no_map_url(raw: str) -> None:
    room = parse_room(raw)
    assert room is not None
    assert (room.code, room.building_prefix, room.map_url) == (raw, raw.split()[0], None)
    assert room.building_name


@pytest.mark.parametrize(
    ("raw", "code", "alias"),
    [
        ("  hs   1 ", "K 041B", "HS 1"),
        ("HS1", "K 041B", "HS 1"),
        ("HS 01", "K 041B", "HS 1"),
        ("HS\u00a018", "S3 Z17", "HS 18"),
        ("k 034d", "K 034D", None),
        (" MT\t226/1", "MT 226/1", None),
    ],
)
def test_spacing_and_case_are_normalised_but_raw_is_kept(
    raw: str, code: str, alias: str | None
) -> None:
    room = parse_room(raw)
    assert room is not None
    assert (room.raw, room.code, room.alias) == (raw, code, alias)


@pytest.mark.parametrize(
    "raw",
    [
        "Online",
        "Festsaal im Wolkenschloss",
        "HS 0",
        "HS 20",  # not in the table
        "HS 99",
        "HS 1A",
        "HS",
        "HS 1, HS 2",
        "K",
        "K 034D Nebenraum",
        "K 034D, K 033C",
        "K034D",
        "S2053",  # S + 2053 or S2 + 053?
        "S 2",
        "K 5",
        "ESH 101",
        "LIT 101",  # not in the official building table
        "SP 101",
        "TNF 005",
        "QQ 101",
        "S6 101",
        "B Ü 101",
        "K ²³¹",  # digits by Unicode, not a room number
        "/",
        "https://example.invalid/K 034D",
    ],
)
def test_unknown_rooms_keep_raw_and_nothing_else(raw: str) -> None:
    assert parse_room(raw) == RoomInfo(
        raw=raw, code=None, building_prefix=None, building_name=None, map_url=None, alias=None
    )


@pytest.mark.parametrize("raw", [None, "", "   ", "\n\t"])
def test_missing_location(raw: str | None) -> None:
    assert parse_room(raw) is None

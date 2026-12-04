"""Hand-curated JKU room table: LOCATION string → building, room code and building page.

There is no per-room URL, so ``map_url`` is always a *building* page. Every URL and lecture-hall
alias below was read from two public JKU pages on 2026-11-29; nothing is derived from a pattern:

* https://www.jku.at/campus/der-jku-campus/gebaeude/ (building pages, German names)
* https://www.jku.at/en/campus/the-jku-campus/lecture-halls-and-seminar-rooms/ (abbreviations,
  lecture hall → room number)

Anything the table does not know keeps its raw text with ``code=None`` (no guessing). That also
applies to abbreviations without an official entry, such as "LIT" or "SP".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.connectors.base import RoomInfo

_BUILDINGS_URL = "https://www.jku.at/campus/der-jku-campus/gebaeude/"


@dataclass(frozen=True, slots=True)
class Building:
    name: str
    slug: str | None  # page below ``_BUILDINGS_URL``; None if JKU lists no building page
    small_numbers: bool = False  # rooms are plain counters ("ESH 1") instead of "K 034D"

    @property
    def map_url(self) -> str | None:
        return f"{_BUILDINGS_URL}{self.slug}/" if self.slug else None


BUILDINGS: dict[str, Building] = {
    "ADM": Building("MED Campus", "med-campus"),
    "ALT": Building("Altenberger Straße", "altenberger-strasse-aubrunnerweg"),
    "AUB": Building("Aubrunnerweg", "altenberger-strasse-aubrunnerweg"),
    "B": Building("Hauptbibliothek", "hauptbibliothek-library-learning-center"),
    "BA": Building("Bankengebäude", "bankengebaeude"),
    "BIB": Building("MED Campus", "med-campus"),
    # The three residence halls have no building page (JKU links a general housing page).
    "ESH": Building("Evangelisches Studierendenheim Dietrich Bonhoeffer", None, True),
    "H1": Building("House of Schools 1", "house-of-schools-1"),
    "HA": Building("Softwarepark Hagenberg", "softwarepark-hagenberg"),
    "HF": Building("Hochschulfondsgebäude", "hochschulfondsgebaeude"),
    "HG": Building("Hörsaalgebäude", "hoersaalgebaeude"),
    "HP": Building("Halbleiterphysik", "halbleiterphysik"),
    "HT": Building("Hörsaaltrakt", "hoersaaltrakt"),
    "J": Building("Juridicum", "juridicum"),
    "K": Building("Keplergebäude", "keplergebaeude"),
    "KEP": Building("Johannes Kepler Heim", None, True),
    "KG": Building("Kopfgebäude", "kopfgebaeude"),
    "KHG": Building("Studierendenheim Franz Jägerstätter", None, True),
    "LAB": Building("MED Campus", "med-campus"),
    "LC": Building("Life Science Center", "life-science-center"),
    "LEH": Building("MED Campus", "med-campus"),
    "LP": Building("Life Science Park", "life-science-park"),
    "MI": Building("Mikroelektronik", "mikroelektronik"),
    "MT": Building("Science Park 1", "science-park-1"),
    "MZ": Building("Managementzentrum", "managementzentrum"),
    "P": Building("Physikgebäude", "physikgebaeude"),
    # "PE" = Petrinum comes from prior art only (docs/research/prior-art.md section 3.2); the
    # official table lists the Petrinum without an abbreviation. Its page is on the index.
    "PE": Building("Petrinum", "petrinum"),
    "S": Building("Schloss Auhof", "schloss-auhof"),
    "S2": Building("Science Park 2", "science-park-2"),
    "S3": Building("Science Park 3", "science-park-3"),
    "S4": Building("Science Park 4", "science-park-4"),
    "S5": Building("Science Park 5", "science-park-5"),
    "T": Building("TNF-Turm", "tnf-turm-und-somnium"),
    "TE": Building("Technikum", "technikum"),
    "U": Building("Softwarepark Hagenberg (RISC)", "softwarepark-hagenberg"),
    "UC": Building("Uni-Center (Mensa)", "uni-center-mensa"),
}

# Hörsaal number → room code, complete list from the lecture-hall table.
LECTURE_HALLS: dict[int, str] = {
    1: "K 041B",
    2: "HT 182E",
    3: "HT 180E",
    4: "HT 179F",
    5: "HT 175G",
    6: "HT 174H",
    7: "HT 172H",
    8: "P 013",
    9: "HG 001",
    10: "HG 101",
    11: "T 005",
    12: "T 006",
    13: "T 007",
    14: "T 008",
    15: "MZ 001A",
    16: "MZ 009A",
    17: "MZ 001B",
    18: "S3 Z17",
    19: "S3 Z18",
}

_HALL_RE = re.compile(r"HS ?0*([1-9][0-9]?)", re.ASCII)
# The space is mandatory: without it "S2053" could be S + 2053 or S2 + 053.
_ROOM_RE = re.compile(r"([A-Z]+[0-9]?) (.+)", re.ASCII)
# "034D", "9908", "226/1", "Z17"
_NUMBER_RE = re.compile(r"(?:[0-9]{3,4}|Z[0-9]{2})[A-Z]?(?:/[0-9]{1,2})?", re.ASCII)
_SMALL_NUMBER_RE = re.compile(r"[1-9][0-9]?", re.ASCII)


def parse_room(location: str | None) -> RoomInfo | None:
    """Resolve a LOCATION. ``None`` for a missing or blank one; never raises."""
    if location is None:
        return None
    text = " ".join(location.split()).upper()
    if not text:
        return None

    if hall := _HALL_RE.fullmatch(text):
        number = int(hall.group(1))
        code = LECTURE_HALLS.get(number)
        return _resolved(location, code, alias=f"HS {number}") if code else _unknown(location)

    if (match := _ROOM_RE.fullmatch(text)) and (building := BUILDINGS.get(match.group(1))):
        number_re = _SMALL_NUMBER_RE if building.small_numbers else _NUMBER_RE
        if number_re.fullmatch(match.group(2)):
            return _resolved(location, text)
    return _unknown(location)


def _resolved(raw: str, code: str, alias: str | None = None) -> RoomInfo:
    prefix = code.split(" ", 1)[0]
    building = BUILDINGS[prefix]
    return RoomInfo(
        raw=raw,
        code=code,
        building_prefix=prefix,
        building_name=building.name,
        map_url=building.map_url,
        alias=alias,
    )


def _unknown(raw: str) -> RoomInfo:
    return RoomInfo(raw=raw, code=None, building_prefix=None, building_name=None, map_url=None)

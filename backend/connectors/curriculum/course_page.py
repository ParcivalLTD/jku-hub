"""A public Studienhandbuch course page (https://studienhandbuch.jku.at/<id>).

First version, written quickly to make the app start again; dedicated tests are still missing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from selectolax.lexbor import LexborHTMLParser

from backend.connectors.base import SourceChanged

_HEADING = re.compile(r"\[\s*([A-Z0-9]+)\s*\]\s*(.+)")


def _text(node: Any) -> str:
    return "\n".join(
        " ".join(line.split()) for line in node.text(separator="\n").splitlines() if line.strip()
    )


@dataclass(frozen=True, slots=True)
class CourseInfo:
    page_id: int
    title: str
    code: str | None
    fields: tuple[tuple[str, str], ...]
    prerequisites: str | None

    def to_json(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "code": self.code,
            "fields": [{"label": a, "text": b} for a, b in self.fields],
            "prerequisites": self.prerequisites,
        }


def parse_course_page(html: str, page_id: int) -> CourseInfo:
    tree = LexborHTMLParser(html)
    content = tree.css_first("div.contentcell")
    heading = content.css_first("h3") if content else None
    match = _HEADING.match(" ".join(heading.text().split())) if heading else None
    if content is None or match is None or "Detailinformationen" not in content.text():
        raise SourceChanged(f"Studienhandbuch page {page_id}: no course heading or details")
    fields: list[tuple[str, str]] = []
    for row in content.css("tr"):
        cells = row.css("td")
        if len(cells) != 2 or cells[0].css_first("strong") is None:
            continue
        if cells[0].css_first("table") or row.parent is None:
            continue
        label = " ".join(cells[0].text().split())
        value = _text(cells[1])
        if label and value and len(label) < 60:
            fields.append((label, value))
    prerequisites = "\n".join(v for k, v in fields if "voraussetzung" in k.lower()) or None
    title = match.group(2).strip()
    # The heading reads "[ CODE ] <abbr>UE</abbr> Title": the type is not part of the title.
    kind = heading.css_first("abbr") if heading else None
    if kind is not None:
        prefix = " ".join(kind.text().split())
        if prefix and title.startswith(f"{prefix} "):
            title = title[len(prefix) + 1 :].strip()
    return CourseInfo(page_id, title, match.group(1), tuple(fields), prerequisites)

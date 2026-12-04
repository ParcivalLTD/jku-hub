"""JKU semesters: winter from 1 October, summer from 1 March."""

from __future__ import annotations

from datetime import date


def current_term(day: date) -> str:
    if day.month >= 10:
        return f"{day.year}W"
    return f"{day.year}S" if day.month >= 3 else f"{day.year - 1}W"


def term_order(term: str) -> tuple[int, int]:
    """Sort key: 2030S < 2030W < 2031S."""
    return int(term[:4]), 1 if term.endswith("W") else 0


def next_term(term: str) -> str:
    year = int(term[:4])
    return f"{year}W" if term.endswith("S") else f"{year + 1}S"

"""File and folder names that are safe on Windows, macOS and Linux.

Names come from Moodle (lecturers type them), so every path segment is cleaned on its own: no
separators, no control or text-direction characters, no Windows-reserved names, no "." or "..",
bounded length. A cleaned segment can never leave the folder it is joined to.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from pathlib import Path

MAX_SEGMENT = 120
_BREAKS = frozenset("\t\n\r\v\f")
_FORBIDDEN = re.compile(r'[<>:"/\\|?*]')
_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"{d}{i}" for d in ("COM", "LPT") for i in [*"123456789", "¹", "²", "³"]}
)


def segment(name: str, fallback: str = "_") -> str:
    """One path segment: a file or folder name, never a path."""
    name = unicodedata.normalize("NFC", name)
    # Cc: control characters; Cf: format characters (text-direction overrides, zero-width …).
    # Tabs and line breaks are Cc too: they become spaces instead.
    name = "".join(
        " " if ch in _BREAKS else ch
        for ch in name
        if ch in _BREAKS or unicodedata.category(ch) not in ("Cc", "Cf")
    )
    name = _FORBIDDEN.sub("_", name)
    name = " ".join(name.split()).strip(" .")
    if not name:
        return fallback
    if name.split(".")[0].strip().upper() in _RESERVED:
        name = "_" + name
    if len(name) > MAX_SEGMENT:
        stem, dot, ext = name.rpartition(".")
        if dot and stem and 0 < len(ext) <= 10:
            name = stem[: MAX_SEGMENT - len(ext) - 1].rstrip(" .") + "." + ext
        else:
            name = name[:MAX_SEGMENT].rstrip(" .")
    return name or fallback


def numbered(path: Path, n: int) -> Path:
    """``name (n).ext``; ``n`` = 1 is the path itself."""
    if n == 1:
        return path
    stem, dot, ext = path.name.rpartition(".")
    if not dot or not stem:
        return path.with_name(f"{path.name} ({n})")
    return path.with_name(f"{stem} ({n}).{ext}")


def free(path: Path, taken: Callable[[Path], bool] = lambda p: p.exists()) -> Path:
    """The first of ``path``, ``name (2).ext``, ``name (3).ext`` … that is not taken."""
    for n in range(1, 10_000):
        candidate = numbered(path, n)
        if not taken(candidate):
            return candidate
    raise OSError(f"no free file name for {path.name}")

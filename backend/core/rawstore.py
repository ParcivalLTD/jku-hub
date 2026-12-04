"""Raw response store for debugging, with rotation.

Keeps the last ``keep`` text responses per (connector, endpoint) under
``<data_dir>/raw/<connector>/<endpoint>/``. Lives in the private data dir (it contains your own
data); never in the repo. Session keys, tokens, names and
e-mail addresses are redacted before writing. Bodies over 5 MB and binary bodies are not stored.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from backend.core.paths import data_dir
from backend.core.redact import scrubber
from backend.core.secrets import get_pii_terms

MAX_BYTES = 5_000_000
_SLUG = re.compile(r"[^A-Za-z0-9_.-]+")


class RawStore:
    def __init__(self, root: Path | None = None, keep: int = 20) -> None:
        self.root = root or data_dir() / "raw"
        self.keep = keep

    def save(self, connector: str, endpoint: str, body: str, content_type: str) -> Path | None:
        if len(body) > MAX_BYTES:
            return None
        ext = (
            "json"
            if "json" in content_type
            else "ics"
            if "calendar" in content_type
            else "html"
            if "html" in content_type
            else "txt"
        )
        folder = self.root / _SLUG.sub("_", connector) / _SLUG.sub("_", endpoint)[:80]
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}.{ext}"
        path.write_text(scrubber(get_pii_terms()).body(body, content_type), encoding="utf-8")
        for old in sorted(folder.iterdir())[: -self.keep]:
            old.unlink(missing_ok=True)
        return path

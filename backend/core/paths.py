"""Filesystem locations for runtime data.

Runtime data (database, raw sync responses, sessions, recon captures) never lives inside the
repository. Default: %LOCALAPPDATA%\\jku-hub on Windows, ~/.local/share/jku-hub on Linux.
Override with JKU_HUB_DATA_DIR (docker compose points it at a volume).
"""

from __future__ import annotations

import os
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "jku-hub"


def _ensure_private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        path.chmod(0o700)
    return path


def data_dir() -> Path:
    override = os.environ.get("JKU_HUB_DATA_DIR")
    path = Path(override) if override else Path(user_data_dir(APP_NAME, appauthor=False))
    return _ensure_private_dir(path)


def secrets_dir() -> Path:
    return _ensure_private_dir(data_dir() / "secrets")


def recon_dir() -> Path:
    return _ensure_private_dir(data_dir() / "recon")

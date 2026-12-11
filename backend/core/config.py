"""Settings from environment variables (prefix ``JKU_HUB_``) or ``.env``. Never secrets."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JKU_HUB_", env_file=".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8321
    # Host header allow-list: protects the local server against DNS rebinding.
    allowed_hosts: list[str] = ["127.0.0.1", "localhost"]
    secure_cookie: bool = False  # set to true behind HTTPS
    scheduler: bool = True
    # No screen (a server or container): JKU logins run in the background with the stored login
    # (set-credentials), also when the owner asks for one in the UI.
    headless: bool = False
    # Reads course sections over AJAX; updates "last access to course" (visible to lecturers).
    moodle_content: bool = False
    # Studienhandbuch page of the programme (default: Bachelorstudium Informatik)
    curriculum_page: int = 1282
    frontend_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "build"
    # Notifications (docs/notifications.md): your own ntfy topic URL; the token is in the keyring.
    ntfy_url: str | None = None
    ntfy_details: bool = False  # false: messages never name courses, grades or rooms
    ntfy_allow_public: bool = False  # the public ntfy.sh is a third party: refused by default
    # Moodle files, saved only by a per-course download the owner confirms: <files_dir>/<term>/<course>
    files_dir: Path = Path.home() / "Uni"
    # The chat assistant (docs/decisions.md "AI-first"): Claude through Anthropic's API. The API key
    # is stored with set-anthropic-key (keyring or encrypted file), never in an environment variable.
    chat_model: str = "claude-opus-5-5"
    chat_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"

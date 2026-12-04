"""Settings from environment variables (prefix ``JKU_HUB_``) or ``.env``. Never secrets."""

from __future__ import annotations

from pathlib import Path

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
    # Local AI (Ollama). Off by default; only this machine unless ai_allow_remote is set.
    ai: bool = False
    ai_url: str = "http://127.0.0.1:11434"
    ai_model: str | None = None
    ai_allow_remote: bool = False

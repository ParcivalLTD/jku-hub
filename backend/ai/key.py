"""The owner's Anthropic API key: stored like every other credential, never in the environment.

The key lives in the OS keyring, or in an encrypted file when ``JKU_HUB_MASTER_KEY_FILE`` is set
(``backend.core.secrets`` decides). Nothing here logs or prints it.
"""

from __future__ import annotations

import anthropic
import httpx2

from backend.core.secrets import delete_credential, get_credential, set_credential

KEY_NAME = "anthropic-api-key"
API_URL = "https://api.anthropic.com"


def get_api_key() -> str | None:
    return get_credential(KEY_NAME)


def set_api_key(value: str) -> None:
    set_credential(KEY_NAME, value)


def delete_api_key() -> None:
    delete_credential(KEY_NAME)


def make_client(api_key: str, http_client: httpx2.Client | None = None) -> anthropic.Anthropic:
    """A client that sends the key only to Anthropic.

    The key is passed explicitly, so the SDK consults no credential from the environment or disk
    (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, profiles, federation). The base URL is pinned, so
    neither ANTHROPIC_BASE_URL nor a profile's base URL can send the key elsewhere.
    """
    return anthropic.Anthropic(api_key=api_key, base_url=API_URL, http_client=http_client)


def make_async_client(
    api_key: str, http_client: httpx2.AsyncClient | None = None
) -> anthropic.AsyncAnthropic:
    """``make_client`` for the chat, which streams asynchronously so that Stop can cancel a read."""
    return anthropic.AsyncAnthropic(api_key=api_key, base_url=API_URL, http_client=http_client)

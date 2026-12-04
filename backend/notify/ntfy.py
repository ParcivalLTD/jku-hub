"""Deliver one message to the owner's own ntfy server.

``POST <topic URL>`` with the message as UTF-8 body and the headers ``Title``, ``Priority``,
``Tags``, ``Click`` (and ``Authorization: Bearer <token>`` when a token is set). Header values that
are not plain printable ASCII are sent as RFC 2047 encoded-words (``=?UTF-8?B?…?=``), which ntfy
decodes; control characters (line breaks) never reach a header.

Refused targets (``refusal``): anything but https, except ``http://`` to this machine
(``localhost``, ``127.0.0.1``, ``[::1]``); the public ``ntfy.sh`` (a third party) unless
``allow_public``; user names or passwords inside the URL; a URL without a topic.

``NotifyError`` texts are safe to store and show: they name the host at most, never the topic
path, the token or the message. Redirects are not followed (the token stays with the host the
owner configured).
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from backend.notify.rules import PRIORITIES, Message

TIMEOUT_S = 10.0
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
PUBLIC_HOST = "ntfy.sh"
_WORD_BYTES = 45  # 45 bytes -> 60 base64 chars -> 72-character encoded-word (RFC 2047: <= 75)
_HINTS = {
    401: "the access token is missing or wrong",
    403: "the access token may not publish to this topic",
    413: "the message is too large",
    429: "too many messages (rate limited)",
}


class NotifyError(Exception):
    """A message was not delivered. ``str()`` is safe: no token, no topic, no message text."""


def refusal(url: str, *, allow_public: bool = False) -> str | None:
    """Why ``url`` may not be used as a target, or None when it may. Never echoes the URL."""
    try:
        parts = urlsplit(url)
        if parts.port == 0:  # .port raises ValueError for a malformed or out-of-range port
            raise ValueError("port 0")
    except ValueError:
        return "the ntfy URL is not a valid URL"
    host = (parts.hostname or "").rstrip(".")
    if parts.scheme not in ("https", "http") or not host:
        return "the ntfy URL must start with https://"
    if parts.scheme == "http" and host not in LOCAL_HOSTS:
        return "the ntfy URL must use https (plain http only for localhost)"
    if parts.username is not None or parts.password is not None:
        return "the ntfy URL must not contain a user name or password; use the access token"
    if not allow_public and (host == PUBLIC_HOST or host.endswith("." + PUBLIC_HOST)):
        return (
            "the public ntfy.sh is a third party and refused; use your own ntfy server "
            "or set JKU_HUB_NTFY_ALLOW_PUBLIC=true"
        )
    if not parts.path.strip("/"):
        return "the ntfy URL has no topic, e.g. https://ntfy.example.org/jkuhub-<random>"
    return None


def send(
    message: Message,
    url: str,
    token: str | None,
    client: httpx.Client,
    *,
    allow_public: bool = False,
    timeout_s: float = TIMEOUT_S,
) -> None:
    """Publish ``message``; raise ``NotifyError`` unless the server answered 2xx."""
    reason = refusal(url, allow_public=allow_public)
    if reason is not None:
        raise NotifyError(reason)
    host = urlsplit(url).hostname or "?"
    if message.priority not in PRIORITIES:
        raise NotifyError(f"unknown priority {message.priority!r}")
    headers = {
        "Title": header_value(message.title),
        "Priority": message.priority,
        "Content-Type": "text/plain; charset=utf-8",
    }
    if message.tags:
        headers["Tags"] = header_value(",".join(message.tags))
    if message.click:
        headers["Click"] = header_value(message.click)
    if token:
        if not (token.isascii() and token.isprintable()) or any(c.isspace() for c in token):
            raise NotifyError("the ntfy access token contains characters a token cannot have")
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = client.post(
            url,
            content=message.body.encode("utf-8"),
            headers=headers,
            timeout=timeout_s,
            follow_redirects=False,
        )
    except httpx.TimeoutException:
        raise NotifyError(f"ntfy server {host} did not answer within {timeout_s:g} s") from None
    except httpx.HTTPError as exc:
        raise NotifyError(f"ntfy server {host} unreachable ({type(exc).__name__})") from None
    if not response.is_success:
        status = response.status_code
        hint = _HINTS.get(status)
        if hint is None and response.is_redirect:
            hint = "redirects are not followed; check the URL"
        elif hint is None and status >= 500:
            hint = "server error"
        raise NotifyError(
            f"ntfy server {host} answered HTTP {status}" + (f": {hint}" if hint else "")
        )


def make_sender(
    url: str, token: str | None, client: httpx.Client, *, allow_public: bool = False
) -> Callable[[Message], None]:
    """``send`` bound to one target, as ``service.run_notifications`` expects it."""

    def deliver(message: Message) -> None:
        send(message, url, token, client, allow_public=allow_public)

    return deliver


def header_value(text: str) -> str:
    """``text`` as a safe header value: plain if printable ASCII, else RFC 2047 encoded-words."""
    text = "".join(" " if not ch.isprintable() else ch for ch in text)
    if text.isascii() and "=?" not in text:
        return text
    words: list[bytes] = []
    chunk = b""
    for ch in text:  # whole characters per word: each word must decode on its own
        encoded = ch.encode("utf-8")
        if chunk and len(chunk) + len(encoded) > _WORD_BYTES:
            words.append(chunk)
            chunk = b""
        chunk += encoded
    words.append(chunk)
    return " ".join(f"=?UTF-8?B?{base64.b64encode(w).decode('ascii')}?=" for w in words)

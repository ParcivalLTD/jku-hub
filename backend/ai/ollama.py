"""Minimal client for a local Ollama server. Personal data may only go to a model you run.

By default only loopback addresses are accepted; ``allow_remote`` is for your own home server
(or ``host.docker.internal`` from the container). Redirects are never followed.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

import httpx

LOOPBACK_NAMES = {"localhost"}
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
MAX_ANSWER = 8000


class AiError(Exception):
    """A safe message for the UI: never contains the prompt."""


def refused(url: str, allow_remote: bool) -> str | None:
    """Why this URL may not be used, or None."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "JKU_HUB_AI_URL must be an http(s) URL"
    if parts.username or parts.password or parts.query or parts.fragment:
        return "JKU_HUB_AI_URL must not contain credentials, a query or a fragment"
    if allow_remote:
        return None
    host = parts.hostname
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host.lower() in LOOPBACK_NAMES
    return None if local else "only a model on this machine is allowed (JKU_HUB_AI_ALLOW_REMOTE)"


class Ollama:
    def __init__(
        self,
        url: str,
        *,
        allow_remote: bool = False,
        transport: httpx.BaseTransport | None = None,
        timeout_s: float = 300.0,
    ) -> None:
        reason = refused(url, allow_remote)
        if reason:
            raise AiError(reason)
        self.base = url.rstrip("/")
        self.transport = transport
        self.timeout_s = timeout_s

    def _client(self, timeout_s: float) -> httpx.Client:
        return httpx.Client(
            transport=self.transport, timeout=timeout_s, follow_redirects=False, trust_env=False
        )

    def models(self) -> list[str]:
        try:
            with self._client(3.0) as c:
                r = c.get(f"{self.base}/api/tags")
        except httpx.HTTPError:
            raise AiError("the local model server is not reachable") from None
        if r.status_code != 200:
            raise AiError(f"the local model server answered {r.status_code}")
        try:
            return [str(m["name"]) for m in r.json()["models"]]
        except (ValueError, KeyError, TypeError):
            raise AiError("the local model server sent an unexpected answer") from None

    def chat(self, model: str, system: str, prompt: str) -> str:
        body = {
            "model": model,
            "stream": False,
            "think": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0.3, "num_predict": 1200},
        }
        try:
            with self._client(self.timeout_s) as c:
                r = c.post(f"{self.base}/api/chat", json=body)
        except httpx.TimeoutException:
            raise AiError("the local model took too long") from None
        except httpx.HTTPError:
            raise AiError("the local model server is not reachable") from None
        if r.status_code != 200:
            raise AiError(f"the local model server answered {r.status_code}")
        try:
            text = str(r.json()["message"]["content"])
        except (ValueError, KeyError, TypeError):
            raise AiError("the local model server sent an unexpected answer") from None
        text = _THINK_RE.sub("", text).strip()
        if not text:
            raise AiError("the local model returned no text")
        return text[:MAX_ANSWER]

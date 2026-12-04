"""ntfy delivery: headers, UTF-8, timeouts, refused targets, and errors that never leak secrets."""

from __future__ import annotations

import base64
import re
from collections.abc import Callable
from email.header import decode_header, make_header

import httpx
import pytest

from backend.notify.ntfy import NotifyError, header_value, make_sender, refusal, send
from backend.notify.rules import DASH, Message

URL = "https://ntfy.example.org/jkuhub-7f3a9c0d1e2b"
TOPIC = "jkuhub-7f3a9c0d1e2b"
TOKEN = "tk_s3cr3tT0k3nV4lu3"
MESSAGE = Message(
    key="change:1",
    title="New grade",
    body=f"Algorithmen und Datenstrukturen {DASH} sehr gut (1)",
    priority="high",
    tags=("mortar_board", "tada"),
    click="https://moodle.jku.at/jku/mod/assign/view.php?id=4711",
)
Handler = Callable[[httpx.Request], httpx.Response]


def client(handler: Handler, seen: list[httpx.Request] | None = None) -> httpx.Client:
    def record(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return handler(request)

    return httpx.Client(transport=httpx.MockTransport(record))


def ok(_: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"id": "abc", "event": "message"})


def decode_words(value: str) -> str:
    """Strict RFC 2047 "B" decoding of what header_value produces."""
    words = value.split(" ")
    raw = b""
    for word in words:
        match = re.fullmatch(r"=\?UTF-8\?B\?([A-Za-z0-9+/=]+)\?=", word)
        assert match, word
        assert len(word) <= 75
        raw += base64.b64decode(match.group(1))
    return raw.decode("utf-8")


def test_send_posts_to_the_topic_with_headers_and_utf8_body() -> None:
    seen: list[httpx.Request] = []
    send(MESSAGE, URL, TOKEN, client(ok, seen))
    (request,) = seen
    assert request.method == "POST"
    assert str(request.url) == URL
    assert request.headers["Title"] == "New grade"
    assert request.headers["Priority"] == "high"
    assert request.headers["Tags"] == "mortar_board,tada"
    assert request.headers["Click"] == MESSAGE.click
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert request.headers["Content-Type"] == "text/plain; charset=utf-8"
    assert request.content.decode("utf-8") == MESSAGE.body
    assert request.extensions["timeout"] == {
        "connect": 10.0,
        "read": 10.0,
        "write": 10.0,
        "pool": 10.0,
    }


def test_without_token_or_extras_only_the_basics_are_sent() -> None:
    seen: list[httpx.Request] = []
    plain = Message(key="k", title="Deadline in 6 hours", body="x", priority="default")
    send(plain, URL, None, client(ok, seen), timeout_s=2.5)
    (request,) = seen
    assert "Authorization" not in request.headers
    assert "Tags" not in request.headers and "Click" not in request.headers
    assert request.headers["Priority"] == "default"
    assert request.extensions["timeout"]["read"] == 2.5
    send(plain, URL, "", client(ok, seen))
    assert "Authorization" not in seen[-1].headers


def test_non_ascii_titles_are_rfc2047_encoded() -> None:
    seen: list[httpx.Request] = []
    title = f"Prüfung {DASH} Übung ✓ " * 5 + "Ende"
    send(Message(key="k", title=title, body="b", priority="low"), URL, None, client(ok, seen))
    header = seen[0].headers["Title"]
    assert header.isascii()
    assert len(header.split(" ")) > 1  # long titles are split into several encoded-words
    assert decode_words(header) == title
    assert str(make_header(decode_header(header))) == title  # an independent RFC 2047 decoder


def test_header_values_never_carry_line_breaks() -> None:
    value = header_value("Neu\r\nX-Injected: 1\tok")
    assert "\r" not in value and "\n" not in value
    assert value == "Neu  X-Injected: 1 ok"
    tricky = header_value("Grüße\r\nX: 1")
    assert "\n" not in tricky and decode_words(tricky) == "Grüße  X: 1"
    assert header_value("plain ASCII") == "plain ASCII"
    assert decode_words(header_value("looks =?like?= a word")) == "looks =?like?= a word"


@pytest.mark.parametrize(
    ("url", "allow_public", "refused"),
    [
        ("https://ntfy.example.org/jkuhub-1", False, False),
        ("https://ntfy.example.org:8443/prefix/jkuhub-1", False, False),
        ("http://localhost:8080/jkuhub-1", False, False),
        ("http://127.0.0.1/jkuhub-1", False, False),
        ("http://[::1]:8080/jkuhub-1", False, False),
        ("https://ntfy.sh/jkuhub-1", False, True),
        ("https://NTFY.SH/jkuhub-1", False, True),
        ("https://ntfy.sh./jkuhub-1", False, True),
        ("https://eu.ntfy.sh/jkuhub-1", False, True),
        ("https://ntfy.sh:443/jkuhub-1", False, True),
        ("https://ntfy.sh/jkuhub-1", True, False),
        ("https://notntfy.sh/jkuhub-1", False, False),
        ("http://ntfy.example.org/jkuhub-1", False, True),
        ("http://localhost.evil.example/jkuhub-1", False, True),
        ("http://127.0.0.1.nip.io/jkuhub-1", False, True),
        ("ftp://ntfy.example.org/jkuhub-1", False, True),
        ("ntfy.example.org/jkuhub-1", False, True),
        ("https://ntfy.example.org/", False, True),
        ("https://ntfy.example.org", False, True),
        ("https://user:pw@ntfy.example.org/jkuhub-1", False, True),
        ("https://ntfy.example.org:99999/jkuhub-1", False, True),
        ("https://[::1/jkuhub-1", False, True),
        ("", False, True),
    ],
)
def test_refused_targets(url: str, allow_public: bool, refused: bool) -> None:
    reason = refusal(url, allow_public=allow_public)
    assert (reason is not None) == refused, reason
    if reason is not None:
        assert "jkuhub-1" not in reason and "pw" not in reason


def test_public_ntfy_is_refused_before_anything_is_sent() -> None:
    seen: list[httpx.Request] = []
    with pytest.raises(NotifyError, match=r"ntfy\.sh"):
        send(MESSAGE, "https://ntfy.sh/jkuhub-1", TOKEN, client(ok, seen))
    with pytest.raises(NotifyError, match="https"):
        send(MESSAGE, "http://ntfy.example.org/jkuhub-1", TOKEN, client(ok, seen))
    assert seen == []
    send(MESSAGE, "https://ntfy.sh/jkuhub-1", None, client(ok, seen), allow_public=True)
    assert len(seen) == 1


def assert_safe(error: NotifyError) -> None:
    text = str(error)
    for secret in (TOKEN, TOPIC, "Algorithmen", "sehr gut", "4711"):
        assert secret not in text, text


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "HTTP 401: the access token is missing or wrong"),
        (403, "HTTP 403"),
        (429, "HTTP 429"),
        (500, "HTTP 500: server error"),
        (404, "HTTP 404"),
        (301, "HTTP 301: redirects are not followed"),
    ],
)
def test_non_2xx_raises_a_safe_error(status: int, expected: str) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        # a server that echoes everything back must not get it into the error text
        echo = f"{request.url} {request.headers.get('authorization')} {request.content!r}"
        return httpx.Response(
            status, text=echo, headers={"location": f"https://evil.example/?{TOKEN}"}
        )

    with pytest.raises(NotifyError, match=expected) as caught:
        send(MESSAGE, URL, TOKEN, client(answer, seen))
    assert_safe(caught.value)
    assert "ntfy.example.org" in str(caught.value)
    assert len(seen) == 1  # redirects are not followed


@pytest.mark.parametrize(
    "exc",
    [
        httpx.ConnectError(f"cannot reach {URL} with Bearer {TOKEN}"),
        httpx.ReadError(f"{TOKEN}"),
        httpx.RemoteProtocolError(f"bad answer to {URL}"),
    ],
)
def test_network_errors_raise_a_safe_error(exc: httpx.HTTPError) -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise exc

    with pytest.raises(NotifyError, match="unreachable") as caught:
        send(MESSAGE, URL, TOKEN, client(fail))
    assert_safe(caught.value)
    assert caught.value.__suppress_context__  # tracebacks do not show the original text


def test_timeout_raises_a_safe_error() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"timed out on {URL} {TOKEN}", request=request)

    with pytest.raises(NotifyError, match=r"did not answer within 10 s") as caught:
        send(MESSAGE, URL, TOKEN, client(slow))
    assert_safe(caught.value)


@pytest.mark.parametrize("token", ["tk_with\nnewline", "tk_ümlaut", "tk with space"])
def test_impossible_tokens_are_refused_without_echo(token: str) -> None:
    seen: list[httpx.Request] = []
    with pytest.raises(NotifyError, match="token") as caught:
        send(MESSAGE, URL, token, client(ok, seen))
    assert token not in str(caught.value) and "tk_" not in str(caught.value)
    assert seen == []


def test_make_sender_binds_the_target() -> None:
    seen: list[httpx.Request] = []
    deliver = make_sender(URL, TOKEN, client(ok, seen))
    deliver(MESSAGE)
    assert str(seen[0].url) == URL
    assert seen[0].headers["Authorization"] == f"Bearer {TOKEN}"
    public = make_sender("https://ntfy.sh/jkuhub-1", None, client(ok, seen))
    with pytest.raises(NotifyError):
        public(MESSAGE)
    assert len(seen) == 1

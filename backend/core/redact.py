"""Redact secrets and personal identifiers from a Playwright-recorded HAR.

Runs automatically at the end of a capture, before anything else reads the HAR. It removes:

* cookie values (request ``Cookie``, response ``Set-Cookie``, HAR cookie arrays) but keeps the
  cookie *names* and attributes, since those document the auth flow;
* auth headers (``Authorization``, CSRF headers, API keys);
* password, OTP, token, ticket, SAML and OAuth values in URLs, form bodies, JSON bodies,
  hidden ``<input>`` fields and inline scripts (Moodle ``sesskey``, ``wstoken``, ...);
* JWTs anywhere in text;
* long random-looking path segments (tokenized feed URLs);
* every occurrence of known PII terms: the username learned from the login POST, the
  matriculation number derived from it, plus any terms passed in (e.g. the name Moodle reports);
* bodies of binary, script and stylesheet responses (kept: size and MIME type).

The redacted HAR is the only form that other tools read. The raw HAR is deleted by the caller.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

REDACTED = "<redacted>"
PII = "<pii>"

SENSITIVE_HEADERS = frozenset(
    {
        "cookie",
        "authorization",
        "proxy-authorization",
        "x-csrf-token",
        "x-xsrf-token",
        "x-auth-token",
        "x-api-key",
    }
)

# Parameter / JSON key names whose values are always secret.
SENSITIVE_KEY_RE = re.compile(
    r"pass(word|wort|wd)?|pwd|secret|token|sesskey|saml(response|art)|relaystate|ticket|otp|"
    r"passport|csrf|xsrf|authenticity|apikey|api_key|authtoken|session_?state|"
    r"fingerprint|deviceattributes|^code$|^state$|^nonce$|^key$|^auth$|^sig(nature)?$",
    re.IGNORECASE,
)
# Parameter / JSON key names whose values identify the user.
USER_KEY_RE = re.compile(
    r"(^|_)(j_)?user(_?name|_?id)?$|^login$|mail$|^matr|^student_?(id|number)$",
    re.IGNORECASE,
)

# JSON keys whose values are personal data (address, birth date, bank details, ...).
PERSONAL_KEY_RE = re.compile(
    r"birth|geburt|nationalit|street|stra(ss|ß)e|^city$|^country$|postal|^zip|phone|telefon|"
    r"iban|^bic$|svnr|ssn|^careof$|gender",
    re.IGNORECASE,
)

_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
_INPUT_TAG_RE = re.compile(r"<input\b[^>]*>", re.IGNORECASE | re.DOTALL)
_ATTR_NAME_RE = re.compile(r"""\bname\s*=\s*["']?([^"'\s>]+)""", re.IGNORECASE)
_ATTR_VALUE_RE = re.compile(r"""(\bvalue\s*=\s*)(["'])(.*?)\2""", re.IGNORECASE | re.DOTALL)
# key: "value" / key=value / key = 'value' inside scripts, JSON-ish text and query strings
_INLINE_SECRET_RE = re.compile(
    r"""(?P<key>["']?(?:sesskey|wstoken|privatetoken|access_token|refresh_token|id_token|"""
    r"""authtoken|token|SAMLResponse|csrf_token|_csrf|ticket|passport|(?:j_)?pass(?:word|wort|wd))["']?\s*[:=]\s*["']?)"""
    r"""(?P<val>[^"'&\s<>,;}]{4,})""",
    re.IGNORECASE,
)
_CUSTOM_SCHEME_TOKEN_RE = re.compile(r"(moodlemobile://token=)\S+", re.IGNORECASE)
_RANDOM_SEGMENT_RE = re.compile(r"(?=[A-Za-z0-9_-]*[A-Za-z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{24,}")
_MATRIKEL_FROM_USERNAME_RE = re.compile(r"^[a-zA-Z]?(\d{7,8})$")
_PLACEHOLDER_RE = re.compile(r"<[a-z]+>")
_K_NUMBER_RE = re.compile(r"\bk\d{8}\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Endpoints that return the logged-in student's own profile (names learned as PII terms).
_PROFILE_URL_RE = re.compile(r"^https://my\.jku\.at/api2/student/?(?:\?|$)")

_TEXT_MIME_HINTS = ("html", "json", "xml", "text/plain", "calendar", "x-www-form-urlencoded")
_DROP_MIME_HINTS = (
    "image/",
    "font/",
    "audio/",
    "video/",
    "application/pdf",
    "application/octet-stream",
    "application/zip",
    "javascript",
    "text/css",
    "application/wasm",
    "font-",
)


class _Redactor:
    def __init__(self, pii_terms: Iterable[str]) -> None:
        terms = sorted({t for t in pii_terms if len(t) >= 4}, key=len, reverse=True)
        self._pii_re = (
            re.compile("|".join(re.escape(t) for t in terms), re.IGNORECASE) if terms else None
        )

    # -- primitives ------------------------------------------------------------------------

    def scrub_pii(self, text: str) -> str:
        if self._pii_re:
            text = self._pii_re.sub(PII, text)
        text = _K_NUMBER_RE.sub(PII, text)
        return _EMAIL_RE.sub("<email>", text)

    def value_for_key(self, key: str, value: str) -> str:
        if not value:
            return value
        if SENSITIVE_KEY_RE.search(key):
            return REDACTED
        if USER_KEY_RE.search(key):
            return PII
        return self.scrub_pii(value)

    def url(self, url: str) -> str:
        if not url:
            return url
        url = _CUSTOM_SCHEME_TOKEN_RE.sub(r"\1" + REDACTED, url)
        try:
            parts = urlsplit(url)
        except ValueError:
            return self.text(url)
        if parts.scheme not in ("http", "https"):
            return self.scrub_pii(_JWT_RE.sub(REDACTED, url))
        path = "/".join(
            REDACTED if _RANDOM_SEGMENT_RE.fullmatch(seg) else seg for seg in parts.path.split("/")
        )
        query = urlencode(
            [
                (k, self.value_for_key(k, v))
                for k, v in parse_qsl(parts.query, keep_blank_values=True)
            ],
            safe="<>",
        )
        fragment = self.text(parts.fragment) if parts.fragment else ""
        return self.scrub_pii(urlunsplit((parts.scheme, parts.netloc, path, query, fragment)))

    def json_value(self, obj: Any, key: str = "") -> Any:
        if isinstance(obj, dict):
            return {k: self.json_value(v, k) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.json_value(v, key) for v in obj]
        if isinstance(obj, str):
            if key and SENSITIVE_KEY_RE.search(key):
                return REDACTED
            if key and obj and (USER_KEY_RE.search(key) or PERSONAL_KEY_RE.search(key)):
                return PII
            return self.text(obj)
        if isinstance(obj, int | float) and key and USER_KEY_RE.search(key):
            return 0
        return obj

    def _input_tag(self, match: re.Match[str]) -> str:
        tag = match.group(0)
        name = _ATTR_NAME_RE.search(tag)
        if name and (SENSITIVE_KEY_RE.search(name.group(1)) or USER_KEY_RE.search(name.group(1))):
            return _ATTR_VALUE_RE.sub(
                lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}{m.group(2)}", tag
            )
        return tag

    def text(self, text: str) -> str:
        if not text:
            return text
        text = _JWT_RE.sub(REDACTED, text)
        text = _CUSTOM_SCHEME_TOKEN_RE.sub(r"\1" + REDACTED, text)
        text = _INPUT_TAG_RE.sub(self._input_tag, text)
        text = _INLINE_SECRET_RE.sub(lambda m: m.group("key") + REDACTED, text)
        return self.scrub_pii(text)

    def body(self, text: str, mime: str) -> str:
        mime = (mime or "").lower()
        if "json" in mime:
            try:
                return json.dumps(self.json_value(json.loads(text)), ensure_ascii=False)
            except ValueError:
                return self.text(text)
        if "x-www-form-urlencoded" in mime:
            pairs = parse_qsl(text, keep_blank_values=True)
            return urlencode([(k, self.value_for_key(k, v)) for k, v in pairs], safe="<>")
        if "multipart/" in mime:
            return REDACTED
        return self.text(text)

    # -- HAR structures --------------------------------------------------------------------

    def headers(self, headers: list[dict[str, Any]]) -> None:
        for h in headers:
            name = str(h.get("name", "")).lower()
            value = str(h.get("value", ""))
            if name == "cookie":
                h["value"] = "; ".join(
                    f"{c.split('=', 1)[0].strip()}={REDACTED}"
                    for c in value.split(";")
                    if c.strip()
                )
            elif name == "set-cookie":
                h["value"] = "\n".join(_redact_set_cookie(line) for line in value.split("\n"))
            elif name in SENSITIVE_HEADERS:
                h["value"] = REDACTED
            elif name in ("location", "referer", "origin", "content-location"):
                h["value"] = self.url(value)
            else:
                h["value"] = self.text(value)

    def entry(self, entry: dict[str, Any]) -> None:
        req = entry.get("request", {})
        res = entry.get("response", {})
        req["url"] = self.url(req.get("url", ""))
        self.headers(req.get("headers", []))
        for c in req.get("cookies", []) + res.get("cookies", []):
            c["value"] = REDACTED
        for q in req.get("queryString", []):
            q["value"] = self.value_for_key(q.get("name", ""), str(q.get("value", "")))
        post = req.get("postData")
        if post:
            for p in post.get("params", []) or []:
                p["value"] = self.value_for_key(p.get("name", ""), str(p.get("value", "")))
            if post.get("text"):
                post["text"] = self.body(post["text"], post.get("mimeType", ""))
        self.headers(res.get("headers", []))
        if res.get("redirectURL"):
            res["redirectURL"] = self.url(res["redirectURL"])
        content = res.get("content", {})
        mime = str(content.get("mimeType", "")).lower()
        if content.get("text"):
            if any(h in mime for h in _DROP_MIME_HINTS) or content.get("encoding") == "base64":
                content["text"] = ""
                content.pop("encoding", None)
                content["_jkuhubDropped"] = True
            else:
                content["text"] = self.body(content["text"], mime)
        entry.pop("_webSocketMessages", None)


def _redact_set_cookie(line: str) -> str:
    if not line.strip():
        return line
    first, _, rest = line.partition(";")
    name = first.split("=", 1)[0].strip()
    return f"{name}={REDACTED}" + (f";{rest}" if rest else "")


def learn_pii_terms(har: dict[str, Any]) -> set[str]:
    """Collect usernames typed into login forms (and the matriculation number they contain)."""
    terms: set[str] = set()
    for entry in har.get("log", {}).get("entries", []):
        post = entry.get("request", {}).get("postData") or {}
        pairs: list[tuple[str, str]] = [
            (str(p.get("name", "")), str(p.get("value", ""))) for p in post.get("params", []) or []
        ]
        text = post.get("text") or ""
        if "x-www-form-urlencoded" in str(post.get("mimeType", "")).lower():
            pairs += parse_qsl(text, keep_blank_values=True)
        for key, value in pairs:
            if USER_KEY_RE.search(key) and value:
                terms.add(value)
                m = _MATRIKEL_FROM_USERNAME_RE.match(value)
                if m:
                    terms.add(m.group(1))
    return {t for t in terms if len(t) >= 4 and not _PLACEHOLDER_RE.search(t)}


def learn_profile_terms(har: dict[str, Any]) -> set[str]:
    """Collect the student's own name, e-mail addresses and matriculation number.

    Sources: the myJKU profile endpoint (``/api2/student``), and the most frequent JKU
    username (``k`` + 8 digits) in the capture, which is the logged-in student's.
    """
    terms: set[str] = set()
    k_numbers: Counter[str] = Counter()
    for entry in har.get("log", {}).get("entries", []):
        req, res = entry.get("request", {}), entry.get("response", {})
        content = res.get("content", {})
        text = str(content.get("text") or "")
        post = str((req.get("postData") or {}).get("text") or "")
        k_numbers.update(
            m.group(0).lower() for m in _K_NUMBER_RE.finditer(f"{req.get('url', '')} {post} {text}")
        )
        if not (
            _PROFILE_URL_RE.match(str(req.get("url", "")))
            and "json" in str(content.get("mimeType", ""))
        ):
            continue
        try:
            body = json.loads(text)
        except ValueError:
            continue
        if not isinstance(body, dict):
            continue
        first, last = body.get("firstName"), body.get("lastName")
        names = [n for n in (first, last) if isinstance(n, str) and n.strip()]
        terms.update(names)
        terms.update(part for n in names for part in n.split() if len(part) >= 4)
        if isinstance(first, str) and isinstance(last, str):
            terms.update({f"{first} {last}", f"{last} {first}", f"{last}, {first}"})
        for key, value in body.items():
            if isinstance(value, bool) or not isinstance(value, str | int):
                continue  # bool is an int subclass: "emailConfirmed": true must not add "True"
            if USER_KEY_RE.search(key) or "mail" in key.lower():
                terms.add(str(value))
    if k_numbers:
        own = k_numbers.most_common(1)[0][0]
        terms.add(own)
        terms.add(own[1:])  # the matriculation number
    return {t for t in terms if len(t) >= 4 and not _PLACEHOLDER_RE.search(t)}


def redact_har(
    har: dict[str, Any], pii_terms: Iterable[str] = ()
) -> tuple[dict[str, Any], set[str]]:
    """Redact ``har`` in place. Returns the HAR and the full set of PII terms applied."""
    terms = set(pii_terms) | learn_pii_terms(har) | learn_profile_terms(har)
    redactor = _Redactor(terms)
    log = har.get("log", {})
    for page in log.get("pages", []):
        page["title"] = redactor.text(str(page.get("title", "")))
    for entry in log.get("entries", []):
        redactor.entry(entry)
    return har, terms


def scrubber(pii_terms: Iterable[str]) -> _Redactor:
    """A text scrubber for other recon tools (summaries, fixture extraction)."""
    return _Redactor(pii_terms)

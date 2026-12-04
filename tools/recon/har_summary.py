"""Turn redacted HARs into an endpoint inventory that describes structure, not data.

For every (method, host, normalized path) it records call count, status codes, query parameter
names, request body field names, response MIME type and size, and a *shape* of the response:

* JSON: keys and value types (strings become ``str``/``datetime``/``url``...), except short
  values of enum-like keys (``type``, ``status``, ``modname``...), which are useful and not personal;
* HTML: title, forms (action, method, input names), table headers, headings, internal link
  patterns (path + parameter names);
* iCalendar: event count, property names, STATUS values, max SEQUENCE, a few LOCATION values.

It also lists the navigation and redirect chain in order, which is how the SSO flows are
reconstructed. Every string that is output passes through the PII scrubber.

Usage:  python -m tools.recon.har_summary <redacted.har> [...] [-o summary.md]
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from tools.recon.har_redact import _Redactor, scrubber

HOST_RE = re.compile(r"(^|\.)jku\.at$", re.IGNORECASE)
STATIC_EXT = re.compile(
    r"\.(js|mjs|css|png|jpe?g|gif|svg|webp|ico|woff2?|ttf|eot|map|mp4|webm)$", re.IGNORECASE
)
ENUM_KEY_RE = re.compile(
    r"(^|_)(type|status|state|kind|category|modname|eventtype|component|format|lang|"
    r"semester|term|role|visibility|grade_?type|exam_?type|course_?type)$",
    re.IGNORECASE,
)
_ISO_DT = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?")
_DE_DT = re.compile(r"^\d{1,2}\.\d{1,2}\.\d{2,4}")
_URL = re.compile(r"^https?://")
_NUMSTR = re.compile(r"^-?\d+([.,]\d+)?$")


def normalize_path(path: str) -> str:
    out = []
    for seg in path.split("/"):
        if re.fullmatch(r"\d{2,}", seg):
            out.append("{n}")
        elif re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", seg, re.I
        ):
            out.append("{uuid}")
        elif re.fullmatch(r"[0-9a-f]{16,}", seg, re.I):
            out.append("{hex}")
        else:
            out.append(seg)
    return "/".join(out) or "/"


def _str_type(value: str) -> str:
    if not value:
        return "str(empty)"
    if value in ("<redacted>", "<pii>"):
        return value
    if _ISO_DT.match(value) or _DE_DT.match(value):
        return "datetime"
    if _URL.match(value):
        return "url"
    if _NUMSTR.match(value):
        return "numstr"
    return "str"


class Shaper:
    def __init__(self, scrub: _Redactor) -> None:
        self.scrub = scrub
        self.enum_values: dict[str, Counter[str]] = defaultdict(Counter)

    def json_shape(self, obj: Any, key: str = "", depth: int = 0) -> Any:
        if depth > 10:
            return "…"
        if isinstance(obj, dict):
            return {k: self.json_shape(v, k, depth + 1) for k, v in list(obj.items())[:80]}
        if isinstance(obj, list):
            if not obj:
                return []
            richest = max(obj[:10], key=lambda x: len(json.dumps(x, default=str)))
            return [self.json_shape(richest, key, depth + 1), f"…len={len(obj)}"]
        if isinstance(obj, bool):
            return "bool"
        if isinstance(obj, int):
            return "int"
        if isinstance(obj, float):
            return "float"
        if obj is None:
            return "null"
        text = str(obj)
        if key and ENUM_KEY_RE.search(key) and 0 < len(text) <= 24:
            clean = self.scrub.scrub_pii(text)
            self.enum_values[key][clean] += 1
            return f"enum:{clean}"
        return _str_type(text)

    def html_shape(self, html: str, base_url: str) -> dict[str, Any]:
        tree = HTMLParser(html)
        base_host = urlsplit(base_url).hostname or ""
        title_node = tree.css_first("title")
        forms = []
        for form in tree.css("form")[:15]:
            inputs = []
            for inp in form.css("input, select, textarea, button")[:60]:
                name = inp.attributes.get("name")
                if name:
                    inputs.append(f"{name}:{inp.attributes.get('type') or inp.tag}")
            action = form.attributes.get("action") or ""
            forms.append(
                {
                    "action": _link_pattern(urljoin(base_url, action), base_host) if action else "",
                    "method": (form.attributes.get("method") or "get").upper(),
                    "fields": inputs,
                }
            )
        tables = []
        for table in tree.css("table")[:20]:
            headers = [
                self.scrub.scrub_pii(th.text(strip=True))[:40] for th in table.css("th")[:25]
            ]
            tables.append(
                {
                    "id/class": table.attributes.get("id") or table.attributes.get("class") or "",
                    "headers": headers,
                    "rows": len(table.css("tr")),
                }
            )
        links = sorted(
            {
                _link_pattern(urljoin(base_url, a.attributes.get("href") or ""), base_host)
                for a in tree.css("a[href]")
                if (a.attributes.get("href") or "").strip()
                and not (a.attributes.get("href") or "").startswith(("#", "javascript:", "mailto:"))
            }
        )
        headings = [
            self.scrub.scrub_pii(h.text(strip=True))[:80] for h in tree.css("h1, h2, h3")[:15]
        ]
        return {
            "title": self.scrub.scrub_pii(title_node.text(strip=True)) if title_node else "",
            "forms": forms,
            "tables": tables,
            "headings": headings,
            "links": links[:120],
        }

    def ics_shape(self, text: str) -> dict[str, Any]:
        unfolded = re.sub(r"\r?\n[ \t]", "", text)
        props: Counter[str] = Counter()
        statuses: Counter[str] = Counter()
        locations: list[str] = []
        max_seq = 0
        events = 0
        for line in unfolded.splitlines():
            name = line.split(":", 1)[0].split(";", 1)[0].upper()
            value = line.split(":", 1)[1] if ":" in line else ""
            if line.startswith("BEGIN:VEVENT"):
                events += 1
            props[name] += 1
            if name == "STATUS":
                statuses[value] += 1
            elif name == "SEQUENCE" and value.isdigit():
                max_seq = max(max_seq, int(value))
            elif name == "LOCATION" and len(locations) < 8 and value not in locations:
                locations.append(self.scrub.scrub_pii(value))
        return {
            "events": events,
            "properties": dict(props.most_common()),
            "status_values": dict(statuses),
            "max_sequence": max_seq,
            "location_examples": locations,
        }


def _link_pattern(url: str, base_host: str) -> str:
    parts = urlsplit(url)
    hostname = parts.hostname or ""  # lowercased, without port
    host = "" if hostname == base_host else hostname
    params = sorted({k for k, _ in parse_qsl(parts.query, keep_blank_values=True)})
    return f"{host}{normalize_path(parts.path)}" + (f"?{'&'.join(params)}" if params else "")


@dataclass
class Endpoint:
    method: str
    host: str
    path: str
    count: int = 0
    statuses: Counter[int] = field(default_factory=Counter)
    query_params: set[str] = field(default_factory=set)
    body_fields: set[str] = field(default_factory=set)
    request_mime: set[str] = field(default_factory=set)
    response_mime: set[str] = field(default_factory=set)
    sizes: list[int] = field(default_factory=list)
    request_headers: set[str] = field(default_factory=set)
    shape: Any = None

    @property
    def key(self) -> str:
        return f"{self.method} {self.host}{self.path}"


_INTERESTING_REQ_HEADERS = re.compile(
    r"^(authorization|x-[a-z-]+|content-type|accept|origin)$", re.IGNORECASE
)


def summarize(har_paths: list[Path], pii_terms: set[str]) -> tuple[str, dict[str, Any]]:
    scrub = scrubber(pii_terms)
    shaper = Shaper(scrub)
    endpoints: dict[str, Endpoint] = {}
    hosts: Counter[str] = Counter()
    flow: list[str] = []
    t0: datetime | None = None

    entries: list[dict[str, Any]] = []
    for path in har_paths:
        entries += json.loads(path.read_text(encoding="utf-8"))["log"]["entries"]
    entries.sort(key=lambda e: e.get("startedDateTime", ""))

    for e in entries:
        req, res = e["request"], e["response"]
        parts = urlsplit(req["url"])
        host = parts.netloc.split(":")[0]
        if not HOST_RE.search(host):
            continue
        hosts[host] += 1
        mime = str(res.get("content", {}).get("mimeType", "")).split(";")[0].strip().lower()
        status = int(res.get("status", 0))
        started = e.get("startedDateTime", "")
        try:
            ts = datetime.fromisoformat(started.replace("Z", "+00:00"))
            t0 = t0 or ts
            rel = f"+{(ts - t0).total_seconds():7.1f}s"
        except ValueError:
            rel = "        "
        location = next(
            (h["value"] for h in res.get("headers", []) if h["name"].lower() == "location"), ""
        )
        if 300 <= status < 400 or mime == "text/html" or req["method"] == "POST":
            loc = ""
            if location:
                loc_parts = urlsplit(urljoin(req["url"], location))
                loc = f"  → {loc_parts.scheme}://{loc_parts.netloc}{normalize_path(loc_parts.path)}"
            flow.append(f"{rel} {req['method']:5} {status} {host}{normalize_path(parts.path)}{loc}")

        if STATIC_EXT.search(parts.path):
            continue
        ep = Endpoint(req["method"], host, normalize_path(parts.path))
        ep = endpoints.setdefault(ep.key, ep)
        ep.count += 1
        ep.statuses[status] += 1
        ep.query_params |= {k for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
        ep.response_mime.add(mime)
        ep.request_headers |= {
            h["name"].lower()
            for h in req.get("headers", [])
            if _INTERESTING_REQ_HEADERS.match(h["name"])
        }
        size = res.get("content", {}).get("size")
        if isinstance(size, int) and size >= 0:
            ep.sizes.append(size)
        post = req.get("postData")
        if post:
            pmime = str(post.get("mimeType", "")).split(";")[0]
            ep.request_mime.add(pmime)
            text = post.get("text") or ""
            if "json" in pmime:
                try:
                    shape = shaper.json_shape(json.loads(text))
                    ep.body_fields.add(json.dumps(shape, ensure_ascii=False))
                except ValueError:
                    pass
            elif "x-www-form-urlencoded" in pmime:
                ep.body_fields |= {k for k, _ in parse_qsl(text, keep_blank_values=True)}
        text = res.get("content", {}).get("text") or ""
        if ep.shape is None and text and 200 <= status < 300:
            try:
                if "json" in mime:
                    ep.shape = shaper.json_shape(json.loads(text))
                elif mime == "text/html":
                    ep.shape = shaper.html_shape(text, req["url"])
                elif "calendar" in mime or text.startswith("BEGIN:VCALENDAR"):
                    ep.shape = shaper.ics_shape(text)
            except (ValueError, RecursionError):
                ep.shape = "unparseable"

    data = {
        "hosts": dict(hosts.most_common()),
        "flow": flow,
        "endpoints": [
            {
                "key": ep.key,
                "count": ep.count,
                "statuses": dict(ep.statuses),
                "query_params": sorted(ep.query_params),
                "request_mime": sorted(ep.request_mime),
                "body_fields": sorted(ep.body_fields),
                "request_headers": sorted(ep.request_headers),
                "response_mime": sorted(ep.response_mime),
                "size_range": [min(ep.sizes), max(ep.sizes)] if ep.sizes else None,
                "shape": ep.shape,
            }
            for ep in sorted(endpoints.values(), key=lambda x: (x.host, x.path, x.method))
        ],
        "enum_values": {k: dict(v.most_common(12)) for k, v in shaper.enum_values.items()},
    }
    return _to_markdown(data), data


def _to_markdown(data: dict[str, Any]) -> str:
    out = ["# Recon capture summary", "", "## Hosts", ""]
    out += [f"- `{h}`: {n} requests" for h, n in data["hosts"].items()]
    out += ["", "## Navigation, redirect and POST flow", "", "```text", *data["flow"], "```", ""]
    out += ["## Endpoints", ""]
    for ep in data["endpoints"]:
        out.append(f"### `{ep['key']}`")
        out.append("")
        out.append(
            f"- calls: {ep['count']}, statuses: {ep['statuses']}, response: "
            f"{', '.join(ep['response_mime']) or '-'}, size: {ep['size_range']}"
        )
        if ep["query_params"]:
            out.append(f"- query params: `{', '.join(ep['query_params'])}`")
        if ep["request_mime"] or ep["body_fields"]:
            out.append(
                f"- request body ({', '.join(ep['request_mime'])}): `{', '.join(ep['body_fields'])}`"
            )
        if ep["request_headers"]:
            out.append(f"- notable request headers: `{', '.join(ep['request_headers'])}`")
        if ep["shape"] is not None:
            out += [
                "",
                "```json",
                json.dumps(ep["shape"], indent=1, ensure_ascii=False)[:6000],
                "```",
            ]
        out.append("")
    if data["enum_values"]:
        out += [
            "## Enum-like values seen",
            "",
            "```json",
            json.dumps(data["enum_values"], indent=1),
            "```",
        ]
    return "\n".join(out)


def main() -> None:
    from backend.core.secrets import get_pii_terms

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("hars", nargs="+", type=Path)
    ap.add_argument(
        "-o", "--out", type=Path, help="markdown output (default: next to the first HAR)"
    )
    args = ap.parse_args()
    md, data = summarize(args.hars, get_pii_terms())
    out = args.out or args.hars[0].with_name("summary.md")
    out.write_text(md, encoding="utf-8")
    out.with_suffix(".json").write_text(
        json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(f"wrote {out} ({len(data['endpoints'])} endpoints)")


if __name__ == "__main__":
    main()

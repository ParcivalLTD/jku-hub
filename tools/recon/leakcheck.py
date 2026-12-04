"""Check redacted recon output (or fixtures) for leaked secrets and personal data.

Prints only counts, field names and value *lengths*, never values, so it is safe to run and
read before anyone looks at the files themselves.

Checks:
1. every PII term from the encrypted store (username, matriculation number, names);
2. JKU usernames (``k`` + 8 digits) anywhere;
3. every form field posted anywhere in a HAR: is its value redacted, PII-marked, or plain?
4. cookie/authorization header values that are not ``<redacted>``;
5. JWT-looking strings.

Usage:  python -m tools.recon.leakcheck <file> [...]
Exit code 1 if anything suspicious was found.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from backend.core.secrets import get_pii_terms
from tools.recon.har_redact import PII, REDACTED

_K_USERNAME = re.compile(r"\bk\d{8}\b", re.IGNORECASE)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.")


def _form_fields(har: dict[str, Any]) -> Counter[str]:
    status: Counter[str] = Counter()
    for e in har.get("log", {}).get("entries", []):
        post = e.get("request", {}).get("postData") or {}
        if "x-www-form-urlencoded" not in str(post.get("mimeType", "")).lower():
            continue
        for key, value in parse_qsl(post.get("text") or "", keep_blank_values=True):
            if value in (REDACTED, PII) or not value:
                kind = value or "empty"
            else:
                kind = f"PLAIN len={len(value)}"
            status[f"{key}: {kind}"] += 1
    return status


def _headers(har: dict[str, Any]) -> Counter[str]:
    bad: Counter[str] = Counter()
    for e in har.get("log", {}).get("entries", []):
        for side in ("request", "response"):
            for h in e.get(side, {}).get("headers", []):
                name = h.get("name", "").lower()
                if name in ("cookie", "set-cookie", "authorization"):
                    for part in re.split(r"[;\n]", h.get("value", "")):
                        if ("=" in part and name != "set-cookie") or part == h["value"].split(";")[
                            0
                        ]:
                            _, _, val = part.partition("=")
                            if val.strip() and val.strip() != REDACTED and name != "authorization":
                                bad[f"{side} {name}"] += 1
                        if name == "authorization" and h["value"] != REDACTED:
                            bad[f"{side} authorization"] += 1
    return bad


def check(path: Path, terms: set[str]) -> bool:
    text = path.read_text(encoding="utf-8")
    lower = text.lower()
    ok = True
    print(f"== {path.name} ({len(text):,} chars)")
    for i, term in enumerate(sorted(terms, key=len, reverse=True), 1):
        n = lower.count(term.lower())
        if n:
            ok = False
        print(f"  pii term #{i} (len {len(term)}): {n} occurrence(s)")
    k = len(_K_USERNAME.findall(text))
    jwt = len(_JWT.findall(text))
    print(f"  k-number pattern: {k}   JWT pattern: {jwt}")
    ok = ok and k == 0 and jwt == 0
    if path.suffix == ".har":
        har = json.loads(text)
        fields = _form_fields(har)
        plain = {f: n for f, n in fields.items() if "PLAIN" in f}
        print(f"  form fields: {len(fields)} distinct, {len(plain)} with plain values")
        for f, n in sorted(plain.items()):
            print(f"    {f}  x{n}")
        bad = _headers(har)
        print(f"  unredacted cookie/auth header values: {dict(bad) or 0}")
        ok = ok and not bad
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("files", nargs="+", type=Path)
    args = ap.parse_args()
    terms = get_pii_terms()
    print(f"{len(terms)} PII term(s) in the encrypted store")
    results = [check(f, terms) for f in args.files]
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main()

"""CLI and re-exports for the redactor, which lives in ``backend.core.redact``."""

from __future__ import annotations

import json

from backend.core.redact import (
    PII,
    REDACTED,
    _Redactor,
    learn_pii_terms,
    learn_profile_terms,
    redact_har,
    scrubber,
)

__all__ = [
    "PII",
    "REDACTED",
    "_Redactor",
    "learn_pii_terms",
    "learn_profile_terms",
    "redact_har",
    "scrubber",
]


def main() -> None:
    """Re-redact HAR files in place with everything learned so far (prints counts only)."""
    import argparse
    from pathlib import Path

    from backend.core.secrets import add_pii_terms, get_pii_terms

    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("hars", nargs="+", type=Path)
    args = ap.parse_args()
    for path in args.hars:
        har = json.loads(path.read_text(encoding="utf-8"))
        before = len(get_pii_terms())
        _, terms = redact_har(har, get_pii_terms())
        add_pii_terms(terms)
        # second pass so terms learned late in the file also scrub earlier entries
        redact_har(har, get_pii_terms())
        path.write_text(json.dumps(har, ensure_ascii=False), encoding="utf-8")
        print(f"{path.name}: re-redacted; PII terms {before} -> {len(get_pii_terms())}")


if __name__ == "__main__":
    main()

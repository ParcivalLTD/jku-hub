"""Tests for tools.recon.har_summary: structure extraction must never leak data values.

Covers path normalization, JSON/HTML/ICS shapes, PII scrubbing of enum values and titles,
and the end-to-end HAR summary (hosts, flow, endpoints).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tools.recon.har_redact import scrubber
from tools.recon.har_summary import Shaper, normalize_path, summarize

PII_NAME = "Erika Musterfrau"
BASE_URL = "https://kusss.jku.at/kusss/start.action"

HTML_PAGE = """<!DOCTYPE html>
<html>
<head><title>KUSSS Notenuebersicht</title></head>
<body>
<h1>Notenuebersicht</h1>
<h2>Semester 2026W</h2>
<form action="/kusss/login.action" method="post">
  <input type="text" name="j_username" value="k01234567">
  <input type="password" name="j_password" value="hunter2-secret">
  <button type="submit" name="_eventId_proceed">Login</button>
</form>
<table id="grades">
  <tr><th>Lehrveranstaltung</th><th>Note</th></tr>
  <tr><td>Algorithmen</td><td>1</td></tr>
  <tr><td>Datenbanken</td><td>2</td></tr>
  <tr><td>Analysis</td><td>3</td></tr>
</table>
<a href="/kusss/notenauskunft.action?lvnr=123&amp;semester=2026W">Noten</a>
<a href="https://kusss.jku.at/kusss/profile.action?tab=x">Profil</a>
<a href="https://moodle.jku.at/x">Moodle</a>
<a href="#">top</a>
<a href="javascript:void(0)">js</a>
<a href="mailto:x@y">mail</a>
</body>
</html>
"""

ICS_TEXT = "\r\n".join(
    [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//test//EN",
        "BEGIN:VEVENT",
        "UID:1@test",
        "SUMMARY:Algorithmen",
        "DESCRIPTION:Long description that",
        "  continues here",
        "LOCATION:HS 1",
        "STATUS:CANCELLED",
        "SEQUENCE:3",
        "END:VEVENT",
        "BEGIN:VEVENT",
        "UID:2@test",
        "SUMMARY:Datenbanken",
        "LOCATION:S3 048",
        "STATUS:CONFIRMED",
        "SEQUENCE:0",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
)


def _shaper(*terms: str) -> Shaper:
    return Shaper(scrubber(set(terms)))


# -- normalize_path -------------------------------------------------------------------------


def test_normalize_numeric_segments_with_two_or_more_digits() -> None:
    assert normalize_path("/api/users/123/grades") == "/api/users/{n}/grades"
    assert normalize_path("/a/42") == "/a/{n}"


def test_single_digit_segments_are_kept() -> None:
    assert normalize_path("/step/7/of/9") == "/step/7/of/9"


def test_uuid_segments_become_uuid_placeholder() -> None:
    path = "/files/550e8400-e29b-41d4-a716-446655440000/meta"
    assert normalize_path(path) == "/files/{uuid}/meta"


def test_long_hex_segments_become_hex_placeholder() -> None:
    assert normalize_path("/tok/0123456789abcdef") == "/tok/{hex}"


def test_short_hex_segments_are_kept() -> None:
    # 15 hex characters: below the 16-character threshold, and not purely numeric
    assert normalize_path("/tok/0123456789abcde") == "/tok/0123456789abcde"


def test_ordinary_segments_are_unchanged() -> None:
    path = "/kusss/notenauskunft.action"
    assert normalize_path(path) == path


def test_root_path() -> None:
    assert normalize_path("/") == "/"


# -- Shaper.json_shape ----------------------------------------------------------------------


def test_scalar_types() -> None:
    s = _shaper()
    assert s.json_shape(42) == "int"
    assert s.json_shape(1.5) == "float"
    assert s.json_shape(True) == "bool"
    assert s.json_shape(None) == "null"
    assert s.json_shape("https://x") == "url"
    assert s.json_shape("2026-11-27T10:00:00") == "datetime"
    assert s.json_shape("27.11.2026") == "datetime"
    assert s.json_shape("42") == "numstr"
    assert s.json_shape("hello") == "str"
    assert s.json_shape("") == "str(empty)"


def test_nested_dict_and_list_shape() -> None:
    s = _shaper()
    obj = {
        "n": 1,
        "ok": False,
        "name": "x",
        "when": "2026-11-27T10:00:00",
        "link": "https://x",
        "code": "42",
        "nested": {"items": [{"a": 1}, {"a": 2}]},
    }
    assert s.json_shape(obj) == {
        "n": "int",
        "ok": "bool",
        "name": "str",
        "when": "datetime",
        "link": "url",
        "code": "numstr",
        "nested": {"items": [{"a": "int"}, "…len=2"]},
    }


def test_empty_list_shape() -> None:
    assert _shaper().json_shape({"items": []}) == {"items": []}


def test_list_uses_richest_item_as_representative() -> None:
    s = _shaper()
    assert s.json_shape([{"a": 1}, {"a": 1, "bb": 2}]) == [{"a": "int", "bb": "int"}, "…len=2"]


def test_enum_like_key_is_reduced_to_enum_value() -> None:
    s = _shaper()
    assert s.json_shape({"type": "VO"}) == {"type": "enum:VO"}
    assert s.json_shape({"status": "CONFIRMED"}) == {"status": "enum:CONFIRMED"}


def test_enum_values_are_counted() -> None:
    s = _shaper()
    s.json_shape({"type": "VO"})
    s.json_shape({"type": "VO"})
    s.json_shape({"type": "UE"})
    assert s.enum_values["type"]["VO"] == 2
    assert s.enum_values["type"]["UE"] == 1


def test_long_value_under_enum_key_is_not_an_enum() -> None:
    s = _shaper()
    assert s.json_shape({"type": "x" * 25}) == {"type": "str"}
    assert "x" * 25 not in s.enum_values.get("type", {})


# -- PII scrubbing -----------------------------------------------------------------------------


def test_pii_in_enum_value_is_scrubbed() -> None:
    s = _shaper(PII_NAME)
    result = s.json_shape({"status": PII_NAME})
    assert result == {"status": "enum:<pii>"}
    assert "Erika" not in json.dumps(result)
    assert "Musterfrau" not in str(dict(s.enum_values))


def test_pii_in_html_title_and_heading_is_scrubbed() -> None:
    html = (
        f"<html><head><title>{PII_NAME} - KUSSS</title></head>"
        f"<body><h1>Willkommen {PII_NAME}</h1></body></html>"
    )
    shape = _shaper(PII_NAME).html_shape(html, BASE_URL)
    assert shape["title"] == "<pii> - KUSSS"
    assert shape["headings"] == ["Willkommen <pii>"]
    assert "Musterfrau" not in json.dumps(shape)


# -- Shaper.html_shape ----------------------------------------------------------------------


def test_html_form_action_method_and_fields() -> None:
    shape = _shaper().html_shape(HTML_PAGE, BASE_URL)
    assert len(shape["forms"]) == 1
    form = shape["forms"][0]
    assert form["action"] == "/kusss/login.action"
    assert form["method"] == "POST"
    assert form["fields"] == [
        "j_username:text",
        "j_password:password",
        "_eventId_proceed:submit",  # <button type="submit">
    ]


def test_html_title_headings_and_tables() -> None:
    shape = _shaper().html_shape(HTML_PAGE, BASE_URL)
    assert shape["title"] == "KUSSS Notenuebersicht"
    assert shape["headings"] == ["Notenuebersicht", "Semester 2026W"]
    assert len(shape["tables"]) == 1
    table = shape["tables"][0]
    assert table["id/class"] == "grades"
    assert table["headers"] == ["Lehrveranstaltung", "Note"]
    # <tr> count includes the header row: 1 header + 3 data rows
    assert table["rows"] == 4


def test_html_links_keep_parameter_names_only() -> None:
    links = _shaper().html_shape(HTML_PAGE, BASE_URL)["links"]
    assert links == [
        "/kusss/notenauskunft.action?lvnr&semester",
        "/kusss/profile.action?tab",
        "moodle.jku.at/x",
    ]


def test_html_excludes_anchor_javascript_and_mailto_links() -> None:
    links = _shaper().html_shape(HTML_PAGE, BASE_URL)["links"]
    assert not any(link.startswith(("#", "javascript:", "mailto:")) for link in links)
    assert not any("void" in link or "x@y" in link for link in links)


def test_html_input_values_never_appear_in_output() -> None:
    shape = _shaper().html_shape(HTML_PAGE, BASE_URL)
    dumped = json.dumps(shape)
    assert "k01234567" not in dumped
    assert "hunter2-secret" not in dumped


# -- Shaper.ics_shape -----------------------------------------------------------------------


def test_ics_event_count_and_statuses() -> None:
    shape = _shaper().ics_shape(ICS_TEXT)
    assert shape["events"] == 2
    assert shape["status_values"] == {"CANCELLED": 1, "CONFIRMED": 1}


def test_ics_max_sequence() -> None:
    assert _shaper().ics_shape(ICS_TEXT)["max_sequence"] == 3


def test_ics_location_examples() -> None:
    assert _shaper().ics_shape(ICS_TEXT)["location_examples"] == ["HS 1", "S3 048"]


def test_ics_folded_lines_are_unfolded() -> None:
    props = _shaper().ics_shape(ICS_TEXT)["properties"]
    # The continuation line must be glued to DESCRIPTION, not parsed as its own property
    assert props["DESCRIPTION"] == 1
    assert not any(name.strip() != name or "CONTINUES" in name for name in props)
    assert props["LOCATION"] == 2


def test_ics_folded_location_value() -> None:
    text = "BEGIN:VEVENT\r\nLOCATION:S3\r\n  048\r\nEND:VEVENT\r\n"
    shape = _shaper().ics_shape(text)
    assert shape["location_examples"] == ["S3 048"]


# -- summarize ----------------------------------------------------------------------------


def _entry(
    started: str,
    method: str,
    url: str,
    status: int,
    mime: str,
    *,
    text: str = "",
    post: dict[str, Any] | None = None,
    headers: list[dict[str, str]] | None = None,
    query: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    request: dict[str, Any] = {
        "method": method,
        "url": url,
        "headers": [{"name": "Accept", "value": "*/*"}],
        "queryString": query or [],
    }
    if post is not None:
        request["postData"] = post
    return {
        "startedDateTime": started,
        "request": request,
        "response": {
            "status": status,
            "headers": headers or [],
            "content": {"mimeType": mime, "text": text, "size": len(text)},
        },
    }


def _write_har(path: Path, entries: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps({"log": {"entries": entries}}), encoding="utf-8")
    return path


def _sample_entries() -> list[dict[str, Any]]:
    return [
        # (a) JSON GET with a query string
        _entry(
            "2026-11-27T10:00:00.000Z",
            "GET",
            "https://kusss.jku.at/api/v1/users/12345/grades?semester=2026W&lang=en",
            200,
            "application/json; charset=utf-8",
            text=json.dumps({"type": "VO", "count": 2, "courses": [{"id": 1}, {"id": 2}]}),
        ),
        # (b) form POST answered with a 302 redirect
        _entry(
            "2026-11-27T10:00:01.000Z",
            "POST",
            "https://kusss.jku.at/kusss/login.action",
            302,
            "text/html",
            post={
                "mimeType": "application/x-www-form-urlencoded",
                "text": "j_username=<redacted>&j_password=<redacted>&_eventId_proceed=",
            },
            headers=[{"name": "Location", "value": "https://kusss.jku.at/kusss/start.action?x=1"}],
        ),
        # (c) non-jku host: must be ignored entirely
        _entry(
            "2026-11-27T10:00:02.000Z",
            "GET",
            "https://example.com/tracker?x=1",
            200,
            "text/html",
            text="<p>hi</p>",
        ),
        # (d) static asset on a jku host: host counted, not an endpoint
        _entry(
            "2026-11-27T10:00:03.000Z",
            "GET",
            "https://static.jku.at/assets/app.js",
            200,
            "application/javascript",
        ),
    ]


def test_summarize_hosts_exclude_foreign_hosts(tmp_path: Path) -> None:
    har = _write_har(tmp_path / "capture.har", _sample_entries())
    _, data = summarize([har], set())
    assert data["hosts"] == {"kusss.jku.at": 2, "static.jku.at": 1}


def test_summarize_flow_contains_redirect_arrow(tmp_path: Path) -> None:
    har = _write_har(tmp_path / "capture.har", _sample_entries())
    _, data = summarize([har], set())
    assert len(data["flow"]) == 1
    line = data["flow"][0]
    assert "POST" in line and "302" in line
    assert "kusss.jku.at/kusss/login.action" in line
    assert "→ https://kusss.jku.at/kusss/start.action" in line


def test_summarize_endpoint_keys_exclude_static_assets(tmp_path: Path) -> None:
    har = _write_har(tmp_path / "capture.har", _sample_entries())
    _, data = summarize([har], set())
    keys = [ep["key"] for ep in data["endpoints"]]
    assert keys == [
        "GET kusss.jku.at/api/v1/users/{n}/grades",
        "POST kusss.jku.at/kusss/login.action",
    ]


def test_summarize_query_params_and_body_fields(tmp_path: Path) -> None:
    har = _write_har(tmp_path / "capture.har", _sample_entries())
    _, data = summarize([har], set())
    by_key = {ep["key"]: ep for ep in data["endpoints"]}
    grades = by_key["GET kusss.jku.at/api/v1/users/{n}/grades"]
    assert grades["query_params"] == ["lang", "semester"]
    assert grades["shape"] == {
        "type": "enum:VO",
        "count": "int",
        "courses": [{"id": "int"}, "…len=2"],
    }
    assert data["enum_values"] == {"type": {"VO": 1}}
    login = by_key["POST kusss.jku.at/kusss/login.action"]
    assert login["body_fields"] == ["_eventId_proceed", "j_password", "j_username"]
    assert login["request_mime"] == ["application/x-www-form-urlencoded"]
    assert login["statuses"] == {302: 1}


def test_summarize_markdown_header(tmp_path: Path) -> None:
    har = _write_har(tmp_path / "capture.har", _sample_entries())
    md, _ = summarize([har], set())
    assert md.startswith("# Recon capture summary")
    assert "→" in md


def test_summarize_scrubs_pii_from_output(tmp_path: Path) -> None:
    entries = [
        _entry(
            "2026-11-27T10:00:00.000Z",
            "GET",
            "https://kusss.jku.at/api/me",
            200,
            "application/json",
            text=json.dumps({"status": PII_NAME}),
        )
    ]
    har = _write_har(tmp_path / "capture.har", entries)
    md, data = summarize([har], {PII_NAME})
    assert "Musterfrau" not in md
    assert data["endpoints"][0]["shape"] == {"status": "enum:<pii>"}

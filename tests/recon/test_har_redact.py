"""The redactor is the only thing standing between a raw capture and anyone reading it.

Every secret planted in this synthetic HAR must be gone after redaction, while the structure
needed to document endpoints (cookie names, form field names, URL paths) must survive.
"""

from __future__ import annotations

import json
from typing import Any

from tools.recon.har_redact import PII, REDACTED, learn_pii_terms, redact_har

PASSWORD = "Sup3r-Secret-Pa55!"
USERNAME = "k01234567"
MATRIKEL = "01234567"
SHIB_COOKIE = "_shibsession_abc=6f1e2d3c4b5a69788796a5b4c3d2e1f0"
MOODLE_SESSION = "q1w2e3r4t5y6u7i8o9p0asdfgh"
SESSKEY = "AbCdEf1234"
SAML = (
    "PHNhbWxwOlJlc3BvbnNlIHhtbG5zOnNhbWxwPSJ1cm46b2FzaXM6bmFtZXM6dGM6U0FNTDoyLjA6cHJvdG9jb2wiPg=="
)
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJrMDEyMzQ1NjcifQ.c2lnbmF0dXJlc2lnbmF0dXJl"
WSTOKEN = "0123456789abcdef0123456789abcdef"
ICAL_TOKEN = "Zx81Kq0Lm3Vb7Nc5Hd2Fg9Js4Ap6Wt1Ye8"
FULL_NAME = "Erika Musterfrau"
APP_TOKEN_B64 = "OWQ4ZWY6Ojp0b2tlbjEyMzo6OnByaXZhdGU0NTY="


def _entry(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "request": {
            "method": "GET",
            "url": "https://example.jku.at/",
            "headers": [],
            "cookies": [],
        },
        "response": {"status": 200, "headers": [], "cookies": [], "content": {}},
    }
    for key, value in overrides.items():
        base[key].update(value)
    return base


def _har() -> dict[str, Any]:
    login_body = (
        f"j_username={USERNAME}&j_password={PASSWORD.replace('!', '%21')}&_eventId_proceed="
    )
    return {
        "log": {
            "pages": [{"title": f"Dashboard | {FULL_NAME}"}],
            "entries": [
                _entry(
                    request={
                        "method": "POST",
                        "url": "https://idp.example.jku.at/idp/profile/SAML2/Redirect/SSO?execution=e1s1",
                        "headers": [{"name": "Cookie", "value": f"{SHIB_COOKIE}; lang=en"}],
                        "postData": {
                            "mimeType": "application/x-www-form-urlencoded",
                            "text": login_body,
                            "params": [
                                {"name": "j_username", "value": USERNAME},
                                {"name": "j_password", "value": PASSWORD},
                            ],
                        },
                    },
                    response={
                        "content": {
                            "mimeType": "text/html",
                            "text": (
                                '<form action="https://moodle.example/Shibboleth.sso/SAML2/POST">'
                                f'<input type="hidden" name="SAMLResponse" value="{SAML}"/>'
                                f'<input value="{SAML}" name="RelayState" type="hidden">'
                                "</form>"
                            ),
                        }
                    },
                ),
                _entry(
                    request={
                        "url": f"https://moodle.example/my/?sesskey={SESSKEY}",
                        "headers": [
                            {"name": "Authorization", "value": f"Bearer {JWT}"},
                            {
                                "name": "Referer",
                                "value": f"https://moodle.example/x?wstoken={WSTOKEN}",
                            },
                        ],
                        "cookies": [{"name": "MoodleSession", "value": MOODLE_SESSION}],
                        "queryString": [{"name": "sesskey", "value": SESSKEY}],
                    },
                    response={
                        "headers": [
                            {
                                "name": "Set-Cookie",
                                "value": f"MoodleSession={MOODLE_SESSION}; path=/; secure; HttpOnly",
                            },
                            {"name": "Location", "value": f"moodlemobile://token={APP_TOKEN_B64}"},
                        ],
                        "redirectURL": f"moodlemobile://token={APP_TOKEN_B64}",
                        "content": {
                            "mimeType": "text/html; charset=utf-8",
                            "text": (
                                f'<script>M.cfg = {{"sesskey":"{SESSKEY}","wwwroot":"x"}};</script>'
                                f'<span class="usertext">{FULL_NAME}</span>'
                                f'<a href="https://kusss.example/kusss/cal?token={ICAL_TOKEN}&lang=en">iCal</a>'
                                f"<p>Matrikelnummer: {MATRIKEL}</p>"
                            ),
                        },
                    },
                ),
                _entry(
                    request={
                        "url": f"https://kusss.example/kusss/published/{ICAL_TOKEN}/calendar.ics"
                    },
                    response={
                        "content": {
                            "mimeType": "application/json",
                            "text": json.dumps(
                                {
                                    "access_token": JWT,
                                    "username": USERNAME,
                                    "courses": [
                                        {"id": 5, "fullname": "Algorithms and Data Structures"}
                                    ],
                                    "privatetoken": "pt-value-123",
                                }
                            ),
                        }
                    },
                ),
                _entry(
                    response={
                        "content": {
                            "mimeType": "image/png",
                            "text": "iVBORw0KGgo=",
                            "encoding": "base64",
                        }
                    }
                ),
            ],
        }
    }


SECRETS = [
    PASSWORD,
    "Sup3r-Secret-Pa55%21",
    USERNAME,
    MATRIKEL,
    "6f1e2d3c4b5a69788796a5b4c3d2e1f0",
    MOODLE_SESSION,
    SESSKEY,
    SAML,
    JWT,
    WSTOKEN,
    ICAL_TOKEN,
    APP_TOKEN_B64,
    "pt-value-123",
    FULL_NAME,
]


def test_no_secret_survives() -> None:
    har, _ = redact_har(_har(), pii_terms={FULL_NAME})
    dumped = json.dumps(har)
    leaked = [s for s in SECRETS if s in dumped]
    assert leaked == []


def test_structure_survives() -> None:
    har, _ = redact_har(_har(), pii_terms={FULL_NAME})
    entries = har["log"]["entries"]
    login = entries[0]["request"]
    assert "j_username=" in login["postData"]["text"]
    assert f"j_password={REDACTED}" in login["postData"]["text"].replace("%3C", "<").replace(
        "%3E", ">"
    )
    assert login["headers"][0]["value"] == f"_shibsession_abc={REDACTED}; lang={REDACTED}"
    assert login["url"].endswith("execution=e1s1")  # flow state ids are not secret
    set_cookie = entries[1]["response"]["headers"][0]["value"]
    assert set_cookie.startswith(f"MoodleSession={REDACTED};") and "HttpOnly" in set_cookie
    assert entries[1]["response"]["headers"][1]["value"] == f"moodlemobile://token={REDACTED}"
    body = json.loads(entries[2]["response"]["content"]["text"])
    assert body["courses"][0]["fullname"] == "Algorithms and Data Structures"
    assert body["username"] == PII
    assert "/published/" in entries[2]["request"]["url"]
    assert entries[3]["response"]["content"]["text"] == ""


def test_learns_username_and_matrikel() -> None:
    assert {USERNAME, MATRIKEL} <= learn_pii_terms(_har())


def test_netiq_login_form_and_fingerprint() -> None:
    body = f"Ecom_User_ID={USERNAME}&Ecom_Password=pw-netiq-123&deviceAttributes=%7B%22screen%22%3A1%7D"
    har = {
        "log": {
            "entries": [
                _entry(
                    request={
                        "method": "POST",
                        "url": "https://access.jku.at/nidp/app/login?sid=0",
                        "postData": {"mimeType": "application/x-www-form-urlencoded", "text": body},
                    }
                ),
                _entry(
                    response={
                        "content": {
                            "mimeType": "text/html",
                            "text": f"<p>Angemeldet: {USERNAME} · Matr. {MATRIKEL} · erika@students.jku.at</p>",
                        }
                    }
                ),
            ]
        }
    }
    redacted, terms = redact_har(har)
    dumped = json.dumps(redacted)
    for secret in (USERNAME, MATRIKEL, "pw-netiq-123", "screen", "erika@students.jku.at"):
        assert secret not in dumped
    assert {USERNAME, MATRIKEL} <= terms
    assert "Ecom_User_ID=" in redacted["log"]["entries"][0]["request"]["postData"]["text"]


def test_any_k_number_and_email_is_scrubbed() -> None:
    har = {
        "log": {
            "entries": [
                _entry(
                    response={
                        "content": {
                            "mimeType": "application/json",
                            "text": json.dumps(
                                {
                                    "participants": [
                                        {"login": "k99887766"},
                                        {"note": "mail max.muster@jku.at or k11223344"},
                                    ]
                                }
                            ),
                        }
                    }
                )
            ]
        }
    }
    dumped = json.dumps(redact_har(har)[0])
    assert (
        "k99887766" not in dumped
        and "k11223344" not in dumped
        and "max.muster@jku.at" not in dumped
    )


def test_learns_own_profile_from_myjku() -> None:
    profile = {
        "firstName": "Erika",
        "lastName": "Musterfrau",
        "studentId": 1234567,
        "emailConfirmed": True,
        "studentForwardingEmail": "erika.m@example.org",
    }
    har = {
        "log": {
            "entries": [
                _entry(
                    request={"url": "https://my.jku.at/api2/student"},
                    response={
                        "content": {"mimeType": "application/json", "text": json.dumps(profile)}
                    },
                ),
                _entry(
                    response={
                        "content": {
                            "mimeType": "text/html",
                            "text": "<h1>Hallo Erika Musterfrau</h1>",
                        }
                    }
                ),
            ]
        }
    }
    redacted, terms = redact_har(har)
    assert {"Erika", "Musterfrau", "Erika Musterfrau", "1234567", "erika.m@example.org"} <= terms
    assert "True" not in terms  # booleans ("emailConfirmed": true) are never PII terms
    dumped = json.dumps(redacted)
    assert "Musterfrau" not in dumped and "Erika" not in dumped and "1234567" not in dumped


def test_personal_profile_fields_are_redacted() -> None:
    profile = {
        "birthDate": "2001-02-03",
        "nationality": "Testland",
        "homeAddress": {
            "street": "Beispielgasse 7",
            "city": "Musterstadt",
            "postalCode": "9999",
            "phoneNumber": "+43 000 111",
        },
    }
    har = {
        "log": {
            "entries": [
                _entry(
                    request={"url": "https://my.jku.at/api2/student"},
                    response={
                        "content": {"mimeType": "application/json", "text": json.dumps(profile)}
                    },
                )
            ]
        }
    }
    dumped = json.dumps(redact_har(har)[0])
    for value in ("2001-02-03", "Testland", "Beispielgasse", "Musterstadt", "9999", "+43 000 111"):
        assert value not in dumped

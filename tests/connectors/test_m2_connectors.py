"""myJKU and curriculum connectors through the sync runner, without network.

The myJKU site is answered from the made-up fixtures in tests/fixtures/myjku by an httpx
MockTransport handler; the Studienhandbuch pages come from tests/fixtures/curriculum.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import keyring
import pytest
from sqlmodel import Session, select

from backend.auth.engine import LoginFailed
from backend.auth.session import SessionStore
from backend.connectors.base import Fact, Health, SyncResult
from backend.connectors.curriculum.connector import CurriculumConnector
from backend.connectors.myjku.connector import MyJkuConnector
from backend.connectors.myjku.parse import Study
from backend.core.db import get_state
from backend.core.models import Course, Exam, Grade, StoredFact
from backend.sync.runner import SyncRunner
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import FakeAuth, FakeConnector, runner, state

FIXTURES = Path(__file__).parents[1] / "fixtures"
MYJKU = FIXTURES / "myjku"
HANDBOOK = (FIXTURES / "curriculum" / "overview.html").read_text(encoding="utf-8")
HANDBOOK_2031 = HANDBOOK.replace(
    'value="9002_2030W" class="dropdownentry" selected>',
    'value="9002_2030W" class="dropdownentry">',
).replace(
    'value="9003_2031W" class="dropdownentry">',
    'value="9003_2031W" class="dropdownentry" selected>',
)
LOGIN_URL = "https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO"
STUDIENHANDBUCH = "https://studienhandbuch.jku.at/curr/"

# part -> (API path, fixture file)
FILES = {
    "term": ("calendar/cockpit/termInfo", "term_info.json"),
    "studies": ("student/studies", "studies.json"),
    "grades": ("student/certificates", "certificates.json"),
    "courses": ("assignment/2030W", "assignments.json"),
    "exams": ("exam/course", "exams.json"),
    "steop": ("student/steop/4711", "steop.json"),
    "terms": ("student/availableTerms", "available_terms.json"),
}
# the parts that a later sync may lose; their names as they appear in last_error
PARTS = {
    "grades": "grades",
    "courses": "courses",
    "exams": "exams",
    "steop": "StEOP",
    "terms": "term dates",
}
# the 404 carries the valid JSON of the part, so only the status code makes it a failure
FAILURES: dict[str, Callable[[Any], httpx.Response]] = {
    "HTTP 500": lambda body: httpx.Response(500),
    "HTTP 404": lambda body: httpx.Response(404, json=body),
    "HTML": lambda body: httpx.Response(
        200, text="<html>Anmeldung</html>", headers={"content-type": "text/html"}
    ),
}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


class MyJkuSite:
    """Answers like my.jku.at from the fixtures. ``broken`` replaces the answer of single parts."""

    def __init__(self) -> None:
        self.broken: dict[str, Callable[[Any], httpx.Response]] = {}
        self.data: dict[str, Any] = {
            part: json.loads((MYJKU / file).read_text(encoding="utf-8"))
            for part, (_, file) in FILES.items()
        }
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api2/")
        for part, (route, _) in FILES.items():
            if path == route or (part == "courses" and path.startswith("assignment/")):
                if part in self.broken:
                    return self.broken[part](self.data[part])
                if part == "courses":
                    return httpx.Response(200, json=in_term(self.data[part], path.split("/")[1]))
                return httpx.Response(200, json=self.data[part])
        return httpx.Response(404)


def in_term(data: Any, term: str) -> Any:
    """The courses of another term: every ``termId`` replaced."""
    if isinstance(data, dict):
        return {k: term if k == "termId" else in_term(v, term) for k, v in data.items()}
    if isinstance(data, list):
        return [in_term(v, term) for v in data]
    return data


def myjku(tmp_path: Path, site: Callable[[httpx.Request], httpx.Response]) -> SyncRunner:
    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "my.jku.at"}]})
    return runner(tmp_path, MyJkuConnector(), handler=site)


def rows[T](r: SyncRunner, model: type[T]) -> list[T]:
    with Session(r.engine) as s:
        return list(s.exec(select(model)).all())


def facts(r: SyncRunner) -> dict[str, Any]:
    return {f.key: f.value for f in rows(r, StoredFact)}


def test_complete_sync_stores_grades_courses_exams_and_facts(tmp_path: Path) -> None:
    site = MyJkuSite()
    r = myjku(tmp_path, site)
    assert r.run("myjku") is Health.OK, state(r, "myjku").last_error
    assert len(rows(r, Grade)) == 4
    assert len(rows(r, Course)) == 3
    assert len(rows(r, Exam)) == 3
    assert {"myjku:term", "myjku:study", "myjku:steop", "myjku:terms"} <= set(facts(r))
    assert len(site.requests) == len(FILES)
    assert {req.method for req in site.requests} == {"GET"}
    assert all(str(req.url).startswith("https://my.jku.at/api2/") for req in site.requests)


@pytest.mark.parametrize("part", list(PARTS))
@pytest.mark.parametrize(
    ("failure", "health"),
    [("HTTP 500", Health.DEGRADED), ("HTTP 404", Health.BROKEN), ("HTML", Health.BROKEN)],
)
def test_first_sync_with_one_failing_part_stores_nothing(
    tmp_path: Path, part: str, failure: str, health: Health
) -> None:
    site = MyJkuSite()
    site.broken[part] = FAILURES[failure]
    r = myjku(tmp_path, site)
    assert r.run("myjku") is health
    assert state(r, "myjku").last_success_at is None
    assert rows(r, Grade) == [] and rows(r, Course) == [] and rows(r, Exam) == []
    assert facts(r) == {}
    with Session(r.engine) as s:
        assert get_state(s, "baseline:myjku") is None


@pytest.mark.parametrize("part", list(PARTS))
@pytest.mark.parametrize("failure", list(FAILURES))
def test_later_sync_with_one_failing_part_is_degraded_and_keeps_the_rest(
    tmp_path: Path, part: str, failure: str
) -> None:
    site = MyJkuSite()
    r = myjku(tmp_path, site)
    assert r.run("myjku") is Health.OK
    old_title = next(x.title for x in rows(r, Exam) if x.source_id == "80001")
    grades, courses, exams = len(rows(r, Grade)), len(rows(r, Course)), len(rows(r, Exam))

    site.data["term"]["ectsSum"] = 9.0
    site.data["exams"][0]["courseClassVariantTitle"] = "Erfundene Analysis"
    site.broken[part] = FAILURES[failure]
    assert r.run("myjku") is Health.DEGRADED
    assert (state(r, "myjku").last_error or "").startswith(f"{PARTS[part]}: ")

    assert facts(r)["myjku:term"]["ects_sum"] == 9.0
    new_title = next(x.title for x in rows(r, Exam) if x.source_id == "80001")
    assert new_title == (old_title if part == "exams" else "Erfundene Analysis")
    assert (len(rows(r, Grade)), len(rows(r, Course)), len(rows(r, Exam))) == (
        grades,
        courses,
        exams,
    )
    assert all(g.removed_at is None for g in rows(r, Grade))
    assert all(c.removed_at is None for c in rows(r, Course))
    assert all(x.removed_at is None for x in rows(r, Exam))


def test_redirect_to_the_login_is_auth_required(tmp_path: Path) -> None:
    def to_login(_: Any) -> httpx.Response:
        return httpx.Response(302, headers={"location": LOGIN_URL})

    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "my.jku.at"}]})
    auth = FakeAuth(LoginFailed("automatic login is paused: rejected"))
    r = runner(tmp_path, MyJkuConnector(), auth=auth, handler=to_login)
    assert r.run("myjku") is Health.AUTH_REQUIRED
    assert auth.logins == 1
    assert "paused" in (state(r, "myjku").last_error or "")
    assert rows(r, Grade) == [] and facts(r) == {}


@pytest.mark.parametrize("part", list(PARTS))
def test_redirect_to_the_login_in_a_later_sync_is_auth_required(tmp_path: Path, part: str) -> None:
    def to_login(_: Any) -> httpx.Response:
        return httpx.Response(302, headers={"location": LOGIN_URL})

    site = MyJkuSite()
    auth = FakeAuth(LoginFailed("automatic login is paused: rejected"))
    SessionStore().save({"cookies": [{"name": "x", "value": "y", "domain": "my.jku.at"}]})
    r = runner(tmp_path, MyJkuConnector(), auth=auth, handler=site)
    assert r.run("myjku") is Health.OK
    grades = len(rows(r, Grade))
    site.broken[part] = to_login
    assert r.run("myjku") is Health.AUTH_REQUIRED
    assert len(rows(r, Grade)) == grades
    assert all(g.removed_at is None for g in rows(r, Grade))


# --- curriculum ---------------------------------------------------------------------------------


class Handbook:
    """The Studienhandbuch: pages not listed are HTTP 404."""

    def __init__(self, pages: dict[int, str] | None = None) -> None:
        self.pages = {9002: HANDBOOK, 9003: HANDBOOK_2031} if pages is None else pages
        self.urls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        page = self.pages.get(int(request.url.path.rsplit("/", 1)[-1]))
        if page is None:
            return httpx.Response(404)
        return httpx.Response(200, text=page, headers={"content-type": "text/html"})


def study(code: str = "UX 999/001", version: str = "2030W") -> dict[str, Any]:
    return Study(
        title="Erfundenes Studium",
        study_code=code,
        curriculum_id=4711,
        version_term=version,
        steop_completed=False,
        inscription_state="ENROLLED",
    ).to_json()


def curriculum(tmp_path: Path, handbook: Handbook, study_fact: dict[str, Any] | None) -> SyncRunner:
    connectors: list[Any] = [CurriculumConnector(9002)]
    if study_fact is not None:
        myjku_stand_in = FakeConnector(SyncResult(facts=[Fact("myjku:study", study_fact)]), "fake")
        connectors.insert(0, myjku_stand_in)
    return runner(tmp_path, *connectors, handler=handbook)


def stored_curriculum(r: SyncRunner) -> dict[str, Any]:
    with Session(r.engine) as s:
        fact = s.get(StoredFact, "curriculum")
        assert fact is not None
        return fact.value


def test_curriculum_waits_for_the_study_fact(tmp_path: Path) -> None:
    handbook = Handbook()
    r = curriculum(tmp_path, handbook, None)
    assert r.run("curriculum") is Health.DEGRADED
    assert "waiting" in (state(r, "curriculum").last_error or "")
    assert handbook.urls == []


def test_curriculum_fetches_the_stored_version_page(tmp_path: Path) -> None:
    handbook = Handbook()
    r = curriculum(tmp_path, handbook, study())
    r.run("fake")
    assert r.run("curriculum") is Health.OK, state(r, "curriculum").last_error
    assert handbook.urls == [STUDIENHANDBUCH + "9002"]
    value = stored_curriculum(r)
    assert (value["term"], value["page_id"], value["code"]) == ("2030W", 9002, "UX 999/001")


def test_curriculum_fetches_the_page_of_another_version(tmp_path: Path) -> None:
    handbook = Handbook()
    r = curriculum(tmp_path, handbook, study(version="2031W"))
    r.run("fake")
    assert r.run("curriculum") is Health.OK, state(r, "curriculum").last_error
    assert handbook.urls == [STUDIENHANDBUCH + "9002", STUDIENHANDBUCH + "9003"]
    assert (stored_curriculum(r)["term"], stored_curriculum(r)["page_id"]) == ("2031W", 9003)


def test_the_last_part_of_the_programme_code_is_enough(tmp_path: Path) -> None:
    r = curriculum(tmp_path, Handbook(), study(code="001"))
    r.run("fake")
    assert r.run("curriculum") is Health.OK, state(r, "curriculum").last_error
    assert stored_curriculum(r)["code"] == "UX 999/001"


@pytest.mark.parametrize(
    ("study_fact", "pages", "text"),
    [
        (study(code="UX 111/222"), None, "another programme"),
        (study(version="2099W"), None, "does not list version 2099W"),
        (study(), {}, "HTTP 404"),
        (study(), {9002: HANDBOOK_2031}, "another curriculum version"),
    ],
    ids=["other-programme", "unlisted-version", "page-404", "page-claims-2031W"],
)
def test_broken_curriculum_keeps_the_stored_one(
    tmp_path: Path, study_fact: dict[str, Any], pages: dict[int, str] | None, text: str
) -> None:
    good = curriculum(tmp_path, Handbook(), study())
    good.run("fake")
    assert good.run("curriculum") is Health.OK
    before = stored_curriculum(good)

    handbook = Handbook(pages)
    r = curriculum(tmp_path, handbook, study_fact)
    r.run("fake")
    assert r.run("curriculum") is Health.BROKEN
    assert text in (state(r, "curriculum").last_error or "")
    assert stored_curriculum(r) == before


def test_a_new_term_does_not_remove_the_courses_of_the_last_term(tmp_path: Path) -> None:
    site = MyJkuSite()
    r = myjku(tmp_path, site)
    assert r.run("myjku") is Health.OK, state(r, "myjku").last_error
    site.data["term"]["termId"] = "2031W"
    assert r.run("myjku") is Health.OK, state(r, "myjku").last_error
    last = [c for c in rows(r, Course) if c.term == "2030W"]
    assert len(last) == 3 and all(c.removed_at is None for c in last)
    assert len([c for c in rows(r, Course) if c.term == "2031W"]) == 3


def test_a_grade_missing_from_a_later_sync_is_removed(tmp_path: Path) -> None:
    site = MyJkuSite()
    r = myjku(tmp_path, site)
    assert r.run("myjku") is Health.OK
    site.data["grades"]["certificates"]["2031S"].pop(0)
    assert r.run("myjku") is Health.OK, state(r, "myjku").last_error
    removed = [g.source_id for g in rows(r, Grade) if g.removed_at is not None]
    assert removed == ["cert-0001"]


def test_a_future_exam_missing_from_a_later_sync_is_removed_a_past_one_is_not(
    tmp_path: Path,
) -> None:
    site = MyJkuSite()
    site.data["exams"][0]["examDateBegin"] = "2099-01-10T08:00:00"
    site.data["exams"][0]["examDateEnd"] = "2099-01-10T10:00:00"
    site.data["exams"][1]["examDateBegin"] = "2020-01-10T08:00:00"
    site.data["exams"][1]["examDateEnd"] = "2020-01-10T10:00:00"
    r = myjku(tmp_path, site)
    assert r.run("myjku") is Health.OK, state(r, "myjku").last_error
    site.data["exams"] = [site.data["exams"][2]]
    assert r.run("myjku") is Health.OK, state(r, "myjku").last_error
    removed = {x.source_id: x.removed_at is not None for x in rows(r, Exam)}
    assert removed == {"80001": True, "80002": False, "80003": False}

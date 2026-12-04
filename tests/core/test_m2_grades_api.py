"""GET /api/grades and GET /api/progress: ECTS average and curriculum progress (no network)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import keyring
import pytest
from fastapi.testclient import TestClient

from backend.api import security
from backend.api.app import Runtime, create_app
from backend.connectors.base import (
    CourseItem,
    Fact,
    GradeItem,
    Health,
    SnapshotScope,
    SyncResult,
)
from backend.connectors.curriculum.parse import parse_curriculum
from backend.connectors.myjku.parse import TermInfo
from backend.core.config import Settings
from tests.core.test_auth import MemoryKeyring
from tests.core.test_runner_api import PASSWORD, FakeConnector, runner, state

NOW = datetime(2030, 10, 7, 8, 0, tzinfo=UTC)
HANDBOOK = (Path(__file__).parents[1] / "fixtures" / "curriculum" / "overview.html").read_text(
    encoding="utf-8"
)
TERM = TermInfo(
    term="2030W",
    begin=date(2030, 10, 1),
    end=date(2031, 2, 28),
    courses_begin=date(2030, 10, 7),
    courses_end=date(2031, 1, 31),
    assignment_count=1,
    ects_sum=3.0,
)


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("JKU_HUB_DATA_DIR", str(tmp_path))
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


def grade(
    n: str,
    title: str,
    term: str | None,
    nr: str | None,
    ects: float,
    gpa: float | None,
    *,
    course_type: str | None = "VL",
    positive: bool = True,
    numeric: bool = True,
    gpa_relevant: bool = True,
    graded_on: date = date(2030, 6, 1),
    recognised: bool = False,
) -> GradeItem:
    return GradeItem(
        source="myjku",
        source_id=n,
        title=title,
        grade="gut" if positive else "nicht genügend",
        grade_short=None,
        numeric=numeric,
        positive=positive,
        gpa_relevant=gpa_relevant,
        gpa_value=gpa,
        ects=ects,
        graded_on=graded_on,
        course_type=course_type,
        lva_nr=nr,
        term=term,
        recognised=recognised,
    )


GRADES = {
    # (ECTS, gpa) of the ones that count: 3*2 + 1.5*1 + 4.5*5 + 3*1 = 33 over 12 ECTS
    "g1": grade("g1", "Cave Geometry", "2030S", "123.456", 3.0, 2.0),
    "g2": grade(
        "g2",
        "Vorkurs Höhlenkunde",
        "2029W",
        "111.222",
        1.5,
        1.0,
        course_type="UE",
        graded_on=date(2030, 1, 15),
    ),
    "g3": grade(
        "g3",
        "Prüfung Drachen",
        "2030S",
        "333.444",
        4.5,
        5.0,
        course_type="UE",
        positive=False,
        graded_on=date(2030, 5, 10),
    ),
    "g4": grade(
        "g4",
        "Anerkannt Fremd",
        "2029W",
        None,
        3.0,
        None,
        course_type=None,
        numeric=False,
        gpa_relevant=False,
        recognised=True,
        graded_on=date(2029, 7, 1),
    ),
    "g5": grade(
        "g5",
        "Freiwillig",
        "2030W",
        "555.666",
        2.0,
        1.0,
        course_type="UE",
        gpa_relevant=False,
        graded_on=date(2030, 9, 20),
    ),
    # a course number the site does not accept as a course key
    "g6": grade(
        "g6",
        "Special Topics",
        "2030S",
        "123456",
        3.0,
        1.0,
        course_type="KV",
        graded_on=date(2030, 4, 1),
    ),
    "g7": grade(
        "g7", "Alt Kurs", "2030S", "777.888", 6.0, 1.0, course_type="UE", graded_on=date(2030, 3, 1)
    ),
}
CURRENT = CourseItem(
    "myjku",
    "2030W-654.321",
    "Seminar in Riddles",
    lva_nrs=("654.321",),
    term="2030W",
    course_type="SE",
    ects=3.0,
)


def result(*, drop: str | None = None, curriculum: bool = True) -> SyncResult:
    facts = [Fact("myjku:term", TERM.to_json())]
    if curriculum:
        facts.append(Fact("curriculum", parse_curriculum(HANDBOOK).to_json()))
    items = [g for n, g in GRADES.items() if n != drop]
    return SyncResult(
        items=[*items, CURRENT],
        facts=facts,
        snapshots=[SnapshotScope("grade", "myjku")],
    )


def serve(tmp_path: Path, *results: SyncResult) -> TestClient:
    security.set_ui_password(PASSWORD)
    r = runner(tmp_path, FakeConnector(list(results)))
    for _ in results:
        assert r.run("fake") is Health.OK, state(r).last_error
    settings = Settings(scheduler=False, allowed_hosts=["testserver"])
    client = TestClient(create_app(Runtime(r.engine, r, settings, now=lambda: NOW)))
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return client


def module(body: dict[str, Any], name: str) -> dict[str, Any]:
    return next(m for m in body["modules"] if m["name"] == name)


@pytest.mark.parametrize("path", ["grades", "progress"])
def test_grades_and_progress_need_a_login(tmp_path: Path, path: str) -> None:
    client = serve(tmp_path, result())
    client.cookies.clear()
    assert client.get(f"/api/{path}").status_code == 401


def test_average_is_weighted_by_ects(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7"))
    average = client.get("/api/grades").json()["average"]
    assert average == {"value": 2.75, "ects": 12.0, "count": 4}  # 33 / 12, not the plain mean 2.25


def test_only_numeric_gpa_relevant_grades_are_averaged(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7"))
    grades = client.get("/api/grades").json()["grades"]
    counted = {g["title"]: g["counts_for_average"] for g in grades}
    assert counted == {
        "Cave Geometry": True,
        "Vorkurs Höhlenkunde": True,
        "Prüfung Drachen": True,  # a failed grade still counts for the average
        "Anerkannt Fremd": False,  # not numeric
        "Freiwillig": False,  # not relevant for the average
        "Special Topics": True,
    }


def test_removed_grade_is_gone_and_does_not_count(tmp_path: Path) -> None:
    client = serve(tmp_path, result(), result(drop="g7"))
    body = client.get("/api/grades").json()
    assert "Alt Kurs" not in [g["title"] for g in body["grades"]]
    assert body["average"] == {"value": 2.75, "ects": 12.0, "count": 4}
    progress = client.get("/api/progress").json()
    assert progress["ects_done"] == 12.5


def test_average_per_term_newest_term_first(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7"))
    by_term = client.get("/api/grades").json()["average_by_term"]
    assert [row["term"] for row in by_term] == ["2030W", "2030S", "2029W"]
    assert by_term[0]["average"] == {"value": None, "ects": 0.0, "count": 0}
    assert by_term[1]["average"] == {
        "value": 3.0,
        "ects": 10.5,
        "count": 3,
    }  # (6 + 22.5 + 3) / 10.5
    assert by_term[2]["average"] == {"value": 1.0, "ects": 1.5, "count": 1}


def test_empty_database_gives_no_average_and_no_error(tmp_path: Path) -> None:
    client = serve(tmp_path, SyncResult())
    grades = client.get("/api/grades")
    assert grades.status_code == 200
    body = grades.json()
    assert body["grades"] == [] and body["average_by_term"] == []
    assert body["average"] == {"value": None, "ects": 0.0, "count": 0}
    progress = client.get("/api/progress")
    assert progress.status_code == 200
    assert progress.json()["ects_total"] is None
    assert progress.json()["modules"] == [] and progress.json()["unmatched"] == []


def test_without_curriculum_every_positive_grade_is_unmatched(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7", curriculum=False))
    progress = client.get("/api/progress").json()
    assert progress["ects_total"] is None and progress["programme"] is None
    assert progress["modules"] == []
    assert progress["ects_done"] == 12.5  # 3 + 1.5 + 3 + 2 + 3, the failed grade is not positive
    assert sorted(g["title"] for g in progress["unmatched"]) == sorted(
        ["Cave Geometry", "Vorkurs Höhlenkunde", "Anerkannt Fremd", "Freiwillig", "Special Topics"]
    )
    grades = client.get("/api/grades").json()["grades"]
    assert {g["module"] for g in grades} == {None}


def test_matching_grades_have_their_module_and_status_done(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7"))
    modules = {g["title"]: g["module"] for g in client.get("/api/grades").json()["grades"]}
    assert modules["Cave Geometry"] == "Vertiefung"
    assert modules["Special Topics"] == "Vertiefung"
    assert modules["Vorkurs Höhlenkunde"] is None

    progress = client.get("/api/progress").json()
    assert (progress["programme"], progress["version"]) == ("Bachelorstudium Drachenkunde", "2030W")
    assert progress["ects_total"] == 37.5  # 9 + 6 + 13.5 + 9
    assert progress["ects_done"] == 12.5
    assert sorted(g["title"] for g in progress["unmatched"]) == sorted(
        ["Vorkurs Höhlenkunde", "Anerkannt Fremd", "Freiwillig"]
    )


def test_course_status_is_done_current_or_open(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7"))
    progress = client.get("/api/progress").json()
    vertiefung = module(progress, "Vertiefung")
    assert [(c["title"], c["status"], c["course_key"]) for c in vertiefung["courses"]] == [
        ("Cave Geometry", "done", "2030S-123.456"),
        ("Special Topics (1,5 ECTS)", "open", None),
        ("Special Topics (3 ECTS)", "done", None),
        ("Special Topics (4,5 ECTS)", "open", None),
        ("Praktikum: Höhlenbau", "open", None),
        ("Seminar in Riddles", "current", "2030W-654.321"),
    ]
    assert (vertiefung["ects_required"], vertiefung["ects_done"]) == (13.5, 6.0)
    grundlagen = module(progress, "Grundlagen")
    assert {c["status"] for c in grundlagen["courses"]} == {"open"}
    assert all(c["course_key"] is None for c in grundlagen["courses"])


def test_course_key_is_null_for_courses_the_hub_does_not_know(tmp_path: Path) -> None:
    client = serve(tmp_path, result(drop="g7"))
    progress = client.get("/api/progress").json()
    vertiefung = module(progress, "Vertiefung")
    unknown = next(c for c in vertiefung["courses"] if c["title"] == "Special Topics (3 ECTS)")
    assert (unknown["status"], unknown["course_key"]) == ("done", None)
    grades = {g["title"]: g for g in client.get("/api/grades").json()["grades"]}
    assert grades["Special Topics"]["course_key"] is None
    assert grades["Cave Geometry"]["course_key"] == "2030S-123.456"
    assert grades["Anerkannt Fremd"]["course_key"] is None
    vorkurs = next(g for g in progress["unmatched"] if g["title"] == "Vorkurs Höhlenkunde")
    assert vorkurs["course_key"] == "2029W-111.222"


def test_a_course_of_another_term_is_not_current(tmp_path: Path) -> None:
    other = CourseItem(
        "myjku",
        "2029W-777.777",
        "Tischmanieren",
        term="2029W",
        lva_nrs=("777.777",),
        course_type="KV",
        ects=3.0,
    )
    res = result(drop="g7")
    res.items.append(other)
    client = serve(tmp_path, res)
    progress = client.get("/api/progress").json()
    found = [c for m in progress["modules"] for c in m["courses"] if c["title"] == "Tischmanieren"]
    assert [(c["status"], c["course_key"]) for c in found] == [("open", None)]

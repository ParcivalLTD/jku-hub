"""The scoped permission to open file and folder pages, and PoliteClient.download."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from backend.connectors.base import AuthRequired, Unavailable
from backend.core.http import PoliteClient, TooLarge
from backend.core.policy import ACTIVITY_VIEW, ForbiddenRequest, check

M = "https://moodle.jku.at"
ALLOWED = [f"{M}/mod/resource/view.php?id=123&redirect=1", f"{M}/mod/folder/view.php?id=9"]
REFUSED_EVEN_WITH_PERMISSION = [
    f"{M}/mod/resource/view.php?id=123",  # without redirect=1
    f"{M}/mod/resource/view.php?id=123&redirect=0",
    f"{M}/mod/resource/view.php?id=123&redirect=1&forceview=1",
    f"{M}/mod/resource/view.php?id=1&id=2&redirect=1",
    f"{M}/mod/resource/view.php?id=abc&redirect=1",
    f"{M}/mod/resource/view.php?id=0&redirect=1",
    f"{M}/mod/resource/view.php?id=0123&redirect=1",
    f"{M}/mod/resource/view.php?r=5&redirect=1",
    f"{M}/mod/folder/view.php?id=9&redirect=1",
    f"{M}/mod/folder/view.php?f=9",
    f"{M}/mod/assign/view.php?id=9",
    f"{M}/mod/quiz/view.php?id=9",
    f"{M}/mod/forum/view.php?id=9",
    f"{M}/course/view.php?id=7",
    f"{M}/mod/resource/view.php/x?id=9&redirect=1",
    f"{M}/mod/folder/download_folder.php?id=9",
    "http://moodle.jku.at/mod/folder/view.php?id=9",
    "https://moodle.jku.at:8443/mod/folder/view.php?id=9",
    "https://me@moodle.jku.at/mod/folder/view.php?id=9",
    f"{M}/mod/folder/view.php?id=9#x",
    "https://evil.example/mod/folder/view.php?id=9",
    "https://www.kusss.jku.at/mod/folder/view.php?id=9",
]


@pytest.mark.parametrize("url", ALLOWED)
def test_file_pages_are_refused_by_default(url: str) -> None:
    with pytest.raises(ForbiddenRequest):
        check("GET", url)


@pytest.mark.parametrize("url", ALLOWED)
def test_file_pages_allowed_with_the_permission(url: str) -> None:
    assert check("GET", url, activity_views=True) is ACTIVITY_VIEW


@pytest.mark.parametrize("url", REFUSED_EVEN_WITH_PERMISSION)
def test_everything_else_stays_refused(url: str) -> None:
    with pytest.raises(ForbiddenRequest):
        check("GET", url, activity_views=True)


@pytest.mark.parametrize("url", ALLOWED)
def test_only_get(url: str) -> None:
    with pytest.raises(ForbiddenRequest):
        check("POST", url, {}, activity_views=True)


def test_the_permission_changes_nothing_else() -> None:
    assert check("GET", f"{M}/my/", activity_views=True).note == check("GET", f"{M}/my/").note
    with pytest.raises(ForbiddenRequest):
        check("GET", "https://www.kusss.jku.at/kusss/lvaregistration.action", activity_views=True)


def client(handler: object, *, activity_views: bool = True, retries: int = 0) -> PoliteClient:
    return PoliteClient(
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
        min_interval_s=0,
        jitter_s=0,
        max_retries=retries,
        sleep=lambda _: None,
        activity_views=activity_views,
    )


def test_a_normal_client_never_opens_a_file_page(tmp_path: Path) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200)

    with pytest.raises(ForbiddenRequest):
        client(handler, activity_views=False).download(
            ALLOWED[0], tmp_path / "f", connector="t", endpoint="t", max_bytes=10
        )
    assert seen == []


FILE = f"{M}/pluginfile.php/1/mod_resource/content/2/a.pdf"


def test_download_follows_the_redirect_and_streams(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "view.php" in str(request.url):
            return httpx.Response(
                303, headers={"location": "/pluginfile.php/1/mod_resource/content/2/a.pdf"}
            )
        return httpx.Response(200, content=b"hello", headers={"content-type": "application/pdf"})

    got = client(handler).download(
        ALLOWED[0], tmp_path / "f", connector="t", endpoint="t", max_bytes=10
    )
    assert got.url == FILE and got.status == 200 and got.size == 5
    assert got.sha256 == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    assert (tmp_path / "f").read_bytes() == b"hello"


def test_every_redirect_hop_is_checked(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.example/x"})

    with pytest.raises(ForbiddenRequest):
        client(handler).download(FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10)
    assert not (tmp_path / "f").exists()


def test_redirect_to_the_login_is_auth_required(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://shibboleth.im.jku.at/idp/x"})

    with pytest.raises(AuthRequired):
        client(handler).download(FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10)


def test_too_large_removes_the_file(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 11)

    with pytest.raises(TooLarge):
        client(handler).download(FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10)
    assert not (tmp_path / "f").exists()


def test_non_200_writes_nothing(tmp_path: Path) -> None:
    got = client(lambda r: httpx.Response(404)).download(
        FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10
    )
    assert got.status == 404 and not (tmp_path / "f").exists()


def test_server_errors_are_retried_then_unavailable(tmp_path: Path) -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, content=b"ok") if len(calls) == 3 else httpx.Response(503)

    got = client(handler, retries=2).download(
        FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10
    )
    assert got.status == 200 and len(calls) == 3
    calls.clear()
    with pytest.raises(Unavailable):
        client(lambda r: httpx.Response(503), retries=1).download(
            FILE, tmp_path / "g", connector="t", endpoint="t", max_bytes=10
        )


def test_too_many_redirects(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": FILE})

    with pytest.raises(Unavailable):
        client(handler).download(FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10)


def test_an_existing_target_is_never_overwritten(tmp_path: Path) -> None:
    (tmp_path / "f").write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        client(lambda r: httpx.Response(200, content=b"new")).download(
            FILE, tmp_path / "f", connector="t", endpoint="t", max_bytes=10
        )
    assert (tmp_path / "f").read_bytes() == b"keep"

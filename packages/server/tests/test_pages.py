"""The built pages open at the address of the server, and the API stays as it was."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web.pages import Pages, PagesError, read_pages
from given_browsers import another_browser, first_sign_in

if sys.platform == "win32":
    import _winapi

PAGE = '<!doctype html><script type="module" src="/assets/index-DVW_0RE0.js"></script>'
SECRET = "the words of another file"
FILES = {
    "index.html": PAGE,
    "assets/index-DVW_0RE0.js": "document.title = 'Officina';",
    "assets/index-DzzdWiPn.css": "body { margin: 0 }",
    "assets/icon.svg": "<svg/>",
    "robots.txt": "User-agent: *",
    ".vite/license.md": "# Licenses",
}
SCRIPT = "/assets/index-DVW_0RE0.js"
# The build writes the licences of the packages in the scripts there.
NOTICES = ".vite/license.md"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A folder as the build leaves it, beside a file that is none of its own."""
    for name, text in FILES.items():
        file = tmp_path / "machine" / "dist" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    (tmp_path / "machine" / "secret.txt").write_text(SECRET, encoding="utf-8")
    return tmp_path / "machine" / "dist"


@pytest.fixture
def built_pages(folder: Path) -> Pages | None:
    return read_pages(folder)


@pytest.fixture
def stranger(api: AsyncClient) -> AsyncClient:
    """A browser in which nobody signed in."""
    return another_browser(api)


async def test_a_stranger_gets_every_file_of_the_build(stranger: AsyncClient) -> None:
    found = {}
    for name in FILES:
        answer = await stranger.get("/" if name == "index.html" else f"/{name}")
        assert (answer.status_code, answer.text) == (200, FILES[name]), name
        found[name] = answer.headers["content-type"].partition(";")[0]
    # Python 3.11 has the older name for a script, and none for Markdown.
    assert found.pop("assets/index-DVW_0RE0.js") in {
        "text/javascript",
        "application/javascript",
    }
    assert found.pop(NOTICES) in {"text/markdown", "application/octet-stream"}
    assert found == {
        "index.html": "text/html",
        "assets/index-DzzdWiPn.css": "text/css",
        "assets/icon.svg": "image/svg+xml",
        "robots.txt": "text/plain",
    }


async def test_the_api_answers_as_before(
    api: AsyncClient, stranger: AsyncClient
) -> None:
    begun = await stranger.get("/api/session")
    assert (begun.status_code, begun.json()["state"]) == (200, "nobody")
    assert (await api.get("/api/projects")).json() == []
    # No page stands in for a path that the API does not know.
    for path in ("/api", "/api/", "/api/nothing", "/api/index.html", f"/api{SCRIPT}"):
        unknown = await api.get(path)
        assert (unknown.status_code, unknown.json()) == (404, {"detail": "Not Found"})
        refused = await stranger.get(path)
        assert refused.status_code == 401, path
        assert refused.json() == {"detail": "Nobody is signed in."}, path


async def test_a_live_connection_goes_to_the_api_alone(
    address: str, signed_in: Any
) -> None:
    headers = {"Cookie": signed_in.headers["Cookie"]}
    async with connect(f"{address}/api/live/changes", additional_headers=headers) as on:
        await (await on.ping())
    # The address of a page is none for a live connection.
    for path in ("/", SCRIPT):
        with pytest.raises(InvalidStatus) as refused:
            async with connect(f"{address}{path}", additional_headers=headers):
                pass
        assert refused.value.response.status_code == 403
    async with connect(f"{address}/api/live/changes") as on:
        with pytest.raises(ConnectionClosed) as closed:
            await on.recv()
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4401


@pytest.mark.parametrize(
    "path",
    [
        "/../secret.txt",
        "/assets/../../secret.txt",
        "/assets/..\\..\\secret.txt",
        "//secret.txt",
        "/./index.html",
        # A folder is not listed, and the page has one address.
        "/assets",
        "/assets/",
        "/index.html",
        "",
    ],
)
async def test_no_address_leads_to_another_file(app: FastAPI, path: str) -> None:
    """A browser puts such a path right by itself, so the server is asked directly."""
    sent: list[Any] = []

    async def send(message: Any) -> None:
        sent.append(message)

    async def receive() -> Any:
        return {"type": "http.request", "body": b"", "more_body": False}

    scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1")],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8400),
        "scheme": "http",
    }
    await app(scope, receive, send)
    assert sent[0]["status"] == 404
    assert sent[1]["body"] == b"There is no page at this address."


async def test_a_path_in_disguise_finds_nothing(stranger: AsyncClient) -> None:
    for path in ("/%2e%2e/secret.txt", "/assets/%2e%2e%2f%2e%2e%2fsecret.txt"):
        assert (await stranger.get(path)).status_code == 404, path


def test_a_link_out_of_the_folder_is_left_out(folder: Path) -> None:
    link, machine = folder / "assets" / "linked", folder.parent
    (machine / "private").mkdir()
    (machine / "private" / "secret.txt").write_text(SECRET, encoding="utf-8")
    if sys.platform == "win32":
        # A junction needs no right that a symbolic link needs there.
        _winapi.CreateJunction(str(machine / "private"), str(link))
    else:
        link.symlink_to(machine / "private", target_is_directory=True)
        (folder / "secret.txt").symlink_to(machine / "secret.txt")
    pages = read_pages(folder)
    assert set(pages) == {"/", *(f"/{name}" for name in FILES if name != "index.html")}
    assert not any(SECRET.encode() in file.content for file in pages.values())


async def test_a_browser_keeps_what_has_a_hash_in_its_name(
    stranger: AsyncClient,
) -> None:
    for path in (SCRIPT, "/assets/index-DzzdWiPn.css"):
        told = (await stranger.get(path)).headers
        assert told.get_list("cache-control") == ["max-age=31536000, immutable"], path
    # Everything else is asked anew each time, the page before all.
    for path in ("/", "/assets/icon.svg", "/robots.txt", f"/{NOTICES}", "/nothing"):
        told = (await stranger.get(path)).headers
        assert told.get_list("cache-control") == ["no-store"], path


async def test_a_page_runs_and_asks_only_what_comes_from_the_server(
    stranger: AsyncClient,
) -> None:
    for path in ("/", SCRIPT):
        told = (await stranger.get(path)).headers
        (policy,) = told.get_list("content-security-policy")
        rules = dict(rule.split(" ", 1) for rule in policy.split("; "))
        # What is not named may not be loaded at all.
        assert rules.pop("default-src") == "'none'"
        for what in ("script-src", "worker-src", "style-src", "connect-src"):
            assert rules.pop(what) == "'self'", what
        assert rules == {
            "img-src": "'self' data: blob:",
            "frame-src": "blob:",
            "base-uri": "'none'",
            "form-action": "'none'",
            "frame-ancestors": "'none'",
        }
        assert told["x-content-type-options"] == "nosniff"
        assert told["referrer-policy"] == "same-origin"
    missing = (await stranger.get("/nothing")).headers["content-security-policy"]
    assert missing == "default-src 'none'; frame-ancestors 'none'"


async def test_a_page_is_only_read(stranger: AsyncClient) -> None:
    assert (await stranger.head("/")).status_code == 200
    for method in ("POST", "PUT", "DELETE", "OPTIONS"):
        answer = await stranger.request(method, "/")
        assert (answer.status_code, answer.headers["allow"]) == (405, "GET, HEAD")


async def test_another_name_gets_no_page(api: AsyncClient) -> None:
    """The page of another site can point its own name at this machine."""
    foreign = another_browser(api, "http://other.example")
    for path in ("/", SCRIPT):
        answer = await foreign.get(path)
        assert (answer.status_code, answer.text) == (400, "Invalid host header")


@pytest.mark.nobody_signed_in
async def test_a_person_signs_in_at_the_address_of_the_page(
    api: AsyncClient, entrance: Entrance
) -> None:
    made = await entrance.users.create_administrator("Ada")
    page = another_browser(api, "http://127.0.0.1:8400")
    assert (await page.get("/")).text == PAGE
    await first_sign_in(page, "Ada", made.password)
    assert (await page.get("/api/me")).json()["name"] == "Ada"
    new = {"name": "cars", "makes_repository": True}
    assert (await page.post("/api/projects", json=new)).status_code == 201
    # The page itself is the same for everybody.
    assert (await page.get("/")).text == PAGE


@pytest.mark.parametrize("missing", ["dist", "index.html", "assets"])
def test_a_folder_without_built_pages_is_refused(folder: Path, missing: str) -> None:
    """The source of the pages has a file index.html too, and is not built."""
    if missing == "dist":
        folder = folder / "nothing"
    else:
        (folder / missing).rename(folder.parent / "moved")
    with pytest.raises(PagesError, match="holds no built pages"):
        read_pages(folder)


def test_a_file_that_cannot_be_read_is_told(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_: Path) -> bytes:
        raise PermissionError

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with pytest.raises(PagesError, match="cannot be read: PermissionError"):
        read_pages(folder)


class TestWithoutPages:
    """The way with the server of the build, which passes ``/api`` on."""

    @pytest.fixture
    def built_pages(self) -> Pages | None:
        return None

    async def test_the_server_answers_its_api_alone(
        self, api: AsyncClient, stranger: AsyncClient
    ) -> None:
        for path in ("/", SCRIPT):
            assert (await stranger.get(path)).status_code == 401, path
            assert (await api.get(path)).json() == {"detail": "Not Found"}, path
        assert (
            json.loads((await stranger.get("/api/session")).text)["state"] == "nobody"
        )

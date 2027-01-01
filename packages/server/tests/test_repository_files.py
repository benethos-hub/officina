"""A person looks into the packed repository of a project."""

from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import uuid4
from zipfile import ZipFile, ZipInfo

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.files import FILE_PART, parts_of
from benethos_officina_common.messaging.packs import (
    BeginPack,
    PackNoted,
    SavePackPart,
)
from benethos_officina_server.domain.projects import unpacking
from benethos_officina_server.domain.projects.packs import (
    PackGoneError,
    RepositoryPacks,
)
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.repository_files import file_of
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.unpacking import UnsafePackError
from given_messages import given

COMMIT, OTHER = "c" * 40, "d" * 40
MADE = datetime(2026, 12, 30, 9, 30, tzinfo=UTC)
PLAIN, LINK = 0o100644, 0o120777
# More than two parts of a pack.
LARGE = bytes(range(250)) * 5_000
TREE = {
    "README.md": b"# Parking",
    "LICENSE": b"free",
    "src/web/app.py": b"print()",
    "src/web/empty.py": b"",
    "src/count.py": b"count",
    "src/Main.py": b"main",
    "srcs.txt": b"beside",
    "docs/plan of the \u201elot\u201c #1 100%.png": b"\x89PNG",
    "docs/large.bin": LARGE,
}


def _zipped(tree: dict[str, bytes], links: dict[str, bytes] | None = None) -> bytes:
    target = BytesIO()
    with ZipFile(target, "w") as made:
        for mode, files in ((PLAIN, tree), (LINK, links or {})):
            for path, content in files.items():
                entry = ZipInfo(path)
                entry.create_system, entry.external_attr = 3, mode << 16
                made.writestr(entry, content)
    return target.getvalue()


async def _packed(
    packs: RepositoryPacks, project: Project, content: bytes, commit: str = COMMIT
) -> None:
    """Bring a pack, as a worker does."""
    pack = (await packs.ask(project.id)).id
    await packs.begin(BeginPack(pack=pack, attempt=1))
    for number in range(1, parts_of(len(content)) + 1):
        part = given(
            SavePackPart,
            pack=pack,
            attempt=1,
            commit=commit,
            committed_at=MADE,
            branch="main",
            size=len(content),
            number=number,
            content=content[(number - 1) * FILE_PART :][:FILE_PART],
        )
        assert await packs.save_part(part) == PackNoted()


@pytest.fixture
async def project(
    with_repository: Callable[[str], Awaitable[Project]], packs: RepositoryPacks
) -> Project:
    project = await with_repository("parking")
    await _packed(packs, project, _zipped(TREE, {"latest": b"src/web"}))
    return project


@pytest.fixture
def url(project: Project) -> str:
    return f"/api/projects/{project.id}/repository-pack"


async def _folder(api: AsyncClient, url: str, path: str | None = None) -> Any:
    asked = {} if path is None else {"path": path}
    answer = await api.get(f"{url}/folder", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_a_person_sees_one_level_of_a_folder(api: AsyncClient, url: str) -> None:
    top = await _folder(api, url)
    assert datetime.fromisoformat(top.pop("committed_at")) == MADE
    unknown = "application/octet-stream"
    assert top == {
        "commit": COMMIT,
        "branch": "main",
        "path": "",
        "folders": ["docs", "src"],
        "files": [
            {"name": "latest", "kind": unknown, "size": 7, "link": True},
            {"name": "LICENSE", "kind": unknown, "size": 4, "link": False},
            {"name": "README.md", "kind": "text/markdown", "size": 9, "link": False},
            {"name": "srcs.txt", "kind": "text/plain", "size": 6, "link": False},
        ],
        "more": 0,
    }
    assert await _folder(api, url, "") == await _folder(api, url)
    src = await _folder(api, url, "src")
    assert (src["path"], src["folders"]) == ("src", ["web"])
    assert [one["name"] for one in src["files"]] == ["count.py", "Main.py"]
    web = await _folder(api, url, "src/web")
    assert (web["folders"], len(web["files"])) == ([], 2)


async def test_the_list_of_a_pack_is_read_beside_the_loop(
    api: AsyncClient, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    threads = []

    def noting(*args: Any) -> ZipFile:
        threads.append(threading.get_ident())
        return ZipFile(*args)

    monkeypatch.setattr(unpacking, "ZipFile", noting)
    await _folder(api, url)
    assert threads
    assert threading.get_ident() not in threads


async def test_no_folder_is_told_that_the_pack_does_not_have(
    api: AsyncClient, url: str
) -> None:
    for path in ("sr", "src/", "/src", "src/..", "README.md", "latest", "Src"):
        answer = await api.get(f"{url}/folder", params={"path": path})
        assert answer.status_code == 404, path
    unknown = f"/api/projects/{uuid4()}/repository-pack"
    assert (await api.get(f"{unknown}/folder")).status_code == 404
    asked = {"path": "README.md", "commit": COMMIT}
    assert (await api.get(f"{unknown}/file", params=asked)).status_code == 404


async def test_a_large_folder_is_told_in_part(
    api: AsyncClient,
    with_repository: Callable[[str], Awaitable[Project]],
    packs: RepositoryPacks,
) -> None:
    project = await with_repository("cars")
    tree = {f"f{n:03}/a.txt": b"" for n in range(600)}
    await _packed(
        packs, project, _zipped(tree | {f"{n:03}.txt": b"" for n in range(600)})
    )
    top = await _folder(api, f"/api/projects/{project.id}/repository-pack")
    assert (len(top["folders"]), len(top["files"]), top["more"]) == (600, 400, 200)
    assert top["files"][-1]["name"] == "399.txt"


async def test_without_a_ready_pack_there_is_nothing_to_see(
    api: AsyncClient,
    project: Project,
    url: str,
    packs: RepositoryPacks,
    projects: Projects,
) -> None:
    bare = await projects.enter("bare")
    assert await _folder(api, f"/api/projects/{bare.id}/repository-pack") is None
    await packs.ask(project.id)
    assert await _folder(api, url) is None
    asked = {"path": "README.md", "commit": COMMIT}
    assert (await api.get(f"{url}/file", params=asked)).status_code == 404


@pytest.mark.parametrize("error", [PackGoneError, UnsafePackError])
async def test_a_pack_that_cannot_be_read_counts_as_none(
    error: type[Exception],
    api: AsyncClient,
    url: str,
    packs: RepositoryPacks,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unpacked(_: Any) -> Any:
        raise error("a moment ago")

    monkeypatch.setattr(packs, "unpacked", unpacked)
    assert await _folder(api, url) is None
    asked = {"path": "README.md", "commit": COMMIT}
    assert (await api.get(f"{url}/file", params=asked)).status_code == 404


async def test_an_empty_repository_has_an_empty_top(
    api: AsyncClient,
    with_repository: Callable[[str], Awaitable[Project]],
    packs: RepositoryPacks,
) -> None:
    project = await with_repository("cars")
    await _packed(packs, project, _zipped({}))
    top = await _folder(api, f"/api/projects/{project.id}/repository-pack")
    assert (top["folders"], top["files"], top["more"]) == ([], [], 0)


@pytest.mark.parametrize("path", list(TREE))
async def test_a_person_loads_one_file(path: str, api: AsyncClient, url: str) -> None:
    answer = await api.get(f"{url}/file", params={"path": path, "commit": COMMIT})
    assert (answer.status_code, answer.content) == (200, TREE[path])
    told = answer.headers
    assert told["content-length"] == str(len(TREE[path]))
    picture = path.endswith(".png")
    assert told["content-type"] == (
        "image/png" if picture else "application/octet-stream"
    )
    assert told["x-content-type-options"] == "nosniff"
    assert "sandbox" in told["content-security-policy"]


async def test_the_name_of_a_file_is_encoded_where_it_has_to_be(
    api: AsyncClient, url: str
) -> None:
    async def named(path: str) -> str:
        asked = {"path": path, "commit": COMMIT}
        answer = await api.get(f"{url}/file", params=asked)
        return str(answer.headers["content-disposition"])

    assert await named("src/web/app.py") == 'attachment; filename="app.py"'
    assert await named("docs/plan of the \u201elot\u201c #1 100%.png") == (
        "attachment; filename*=UTF-8''"
        "plan%20of%20the%20%E2%80%9Elot%E2%80%9C%20%231%20100%25.png"
    )


async def test_what_is_not_handed_out(
    api: AsyncClient, project: Project, url: str, packs: RepositoryPacks
) -> None:
    async def asked(**fields: str) -> int:
        return (await api.get(f"{url}/file", params=fields)).status_code

    for path in ("latest", "src", "latest/app.py", "../README.md", "/README.md"):
        assert await asked(path=path, commit=COMMIT) == 404, path
    assert await asked(path="README.md", commit=OTHER) == 404
    assert await asked(path="README.md") == 422
    assert await asked(path="README.md", commit="main") == 422
    assert await asked(commit=COMMIT) == 422
    await _packed(packs, project, _zipped({"README.md": b"new"}), OTHER)
    assert await asked(path="README.md", commit=COMMIT) == 404
    assert await asked(path="README.md", commit=OTHER) == 200


async def test_a_person_loads_the_pack_as_it_is(
    api: AsyncClient, url: str, packs: RepositoryPacks, projects: Projects
) -> None:
    answer = await api.get(f"{url}/content", params={"commit": COMMIT})
    assert answer.status_code == 200, answer.text
    assert answer.content == _zipped(TREE, {"latest": b"src/web"})
    told = answer.headers
    assert told["content-disposition"] == (
        'attachment; filename="parking-main-ccccccc.zip"'
    )
    assert told["content-type"] == "application/zip"
    assert told["content-length"] == str(len(answer.content))
    assert told["x-content-type-options"] == "nosniff"

    bare = await projects.enter("bare")
    empty = f"/api/projects/{bare.id}/repository-pack"
    unknown = f"/api/projects/{uuid4()}/repository-pack"
    for path, commit in ((url, OTHER), (empty, COMMIT), (unknown, COMMIT)):
        asked = await api.get(f"{path}/content", params={"commit": commit})
        assert asked.status_code == 404
    assert (await api.get(f"{url}/content")).status_code == 422


async def test_the_archive_of_a_repository_of_the_system_has_the_same_form(
    api: AsyncClient, projects: Projects, packs: RepositoryPacks, threads: Threads
) -> None:
    project = await projects.enter("cars", makes_repository=True)
    thread = await threads.open(project.id, "Count", None)
    run_id = await threads.enter(thread.id, "Count the cars.")
    async with packs._database.transaction() as data:
        await data.runs.set_start(run_id, "main", COMMIT, None)
    await _packed(packs, project, _zipped({}))
    path = f"/api/projects/{project.id}/repository-pack/content"
    answer = await api.get(path, params={"commit": COMMIT})
    named = answer.headers["content-disposition"]
    assert named == 'attachment; filename="cars-main-ccccccc.zip"'


async def test_a_file_breaks_off_when_its_pack_is_replaced(
    project: Project, packs: RepositoryPacks
) -> None:
    file = await file_of(packs, project.id, "docs/large.bin", COMMIT)
    assert await anext(file.content)
    await packs.ask(project.id)
    with pytest.raises(PackGoneError):
        async for _ in file.content:
            pass

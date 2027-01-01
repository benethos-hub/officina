"""A person takes the repository of a project along, through the whole system."""

from __future__ import annotations

import asyncio
import secrets
import shutil
import subprocess
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import httpx
import pytest
from pydantic_ai.messages import ModelResponse, TextPart

from benethos_officina_common.messaging.files import FILE_PART
from benethos_officina_worker.copies.folders import remove_folder

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
REMOTE = "https://git.example/team/parking.git"


def _done(*_: Any) -> ModelResponse:
    return ModelResponse([TextPart("done")])


@pytest.fixture
def copies(tmp_path: Path) -> Path:
    folder = tmp_path / "copies"
    folder.mkdir()
    return folder


@pytest.fixture
def folder(trial_repository: Path, tmp_path: Path) -> Path:
    """The repository of a project below the folder of the worker."""
    folder = tmp_path / "repositories" / "parking"
    shutil.copytree(trial_repository, folder)
    return folder


async def _packed(api: httpx.AsyncClient, project: str) -> dict[str, Any]:
    """Ask for a pack and wait until it is ready or failed."""
    asked = await api.post(f"{project}/repository-pack")
    assert asked.status_code == 202, asked.text
    async with asyncio.timeout(30):
        while True:
            pack = (await api.get(f"{project}/repository-pack")).json()
            if pack["state"] in ("ready", "failed"):
                return dict(pack)
            await asyncio.sleep(0.02)


async def _ran(line: Any, api: httpx.AsyncClient) -> str:
    """Let an agent read in a project, and return where the project is asked for.

    A project has nothing to pack before its first run.
    """
    await line.enter("say done", "reader")
    assert await line.ended() == ["finished"]
    (project,) = (await api.get("/api/projects")).json()
    return f"/api/projects/{project['id']}"


async def test_the_archive_of_a_project_holds_its_repository(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    folder: Path,
    copies: Path,
    commit_file: Any,
) -> None:
    # It travels in more than one part, and packing does not make it smaller.
    large = secrets.token_hex(FILE_PART)
    commit = commit_file(folder, "large.txt", large)
    (folder / "draft.txt").write_text("nobody committed this")
    line = await open_line(name="parking", repository=folder)
    async with run_worker(_done, copies, copies, repositories=folder.parent):
        project = await _ran(line, api)
        pack = await _packed(api, project)
    assert (pack["state"], pack["commit"]) == ("ready", commit)
    assert pack["size"] > FILE_PART

    answer = await api.get(f"{project}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        assert commit in archive.read("project.md").decode()
        assert archive.read("repository/large.txt").decode() == large
        names = [one for one in archive.namelist() if one.startswith("repository/")]
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=folder, check=True, capture_output=True, text=True
    )
    assert sorted(names) == sorted(
        f"repository/{path}" for path in tracked.stdout.split()
    )


async def test_a_person_hears_that_the_repository_is_gone(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    folder: Path,
    copies: Path,
) -> None:
    line = await open_line(name="parking", repository=folder)
    async with run_worker(_done, copies, copies, repositories=folder.parent):
        project = await _ran(line, api)
        remove_folder(folder)
        pack = await _packed(api, project)
    assert pack["state"] == "failed"
    assert "have no repository parking_" in pack["reason"]
    assert str(folder.parent) not in pack["reason"]
    assert await _files(api, project) == []


class TestOfAClone:
    @pytest.fixture
    def without_tls(self, git_remote: Any) -> list[str]:
        return [git_remote.host]

    async def test_an_address_that_was_never_fetched_from_is_said(
        self,
        api: httpx.AsyncClient,
        open_line: OpenLine,
        run_worker: RunWorker,
        git_remote: Any,
        trial_repository: Path,
        copies: Path,
        tmp_path: Path,
    ) -> None:
        git_remote.public = True
        git_remote.take(trial_repository, "main")
        repositories = tmp_path / "repositories"
        repositories.mkdir()
        line = await open_line(name="parking", remote=git_remote.address)
        async with run_worker(_done, copies, copies, repositories=repositories):
            project = await _ran(line, api)
            # The worker cloned it, and it can be taken along.
            assert "parking.py" in "".join(await _files(api, project, pack=True))
            changed = await api.patch(project, json={"remote": REMOTE})
            assert changed.status_code == 200, changed.text
            pack = await _packed(api, project)
        assert pack["state"] == "failed"
        assert "fetched" in pack["reason"]
        assert str(tmp_path) not in pack["reason"]


async def _files(
    api: httpx.AsyncClient, project: str, *, pack: bool = False
) -> list[str]:
    """Return the files of the repository in the archive of a project."""
    if pack:
        assert (await _packed(api, project))["state"] == "ready"
    answer = await api.get(f"{project}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        return [one for one in archive.namelist() if one.startswith("repository/")]

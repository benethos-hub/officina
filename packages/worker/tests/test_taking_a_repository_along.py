"""A person takes the repository of a project along, through the whole system."""

from __future__ import annotations

import asyncio
import secrets
import shutil
import subprocess
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import httpx
import pytest

from benethos_officina_common.messaging.files import FILE_PART

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
REMOTE = "https://git.example/team/parking.git"


def _no_model(*_: Any) -> Any:
    raise AssertionError("No model is asked for a pack.")


@pytest.fixture
def folder(trial_repository: Path, tmp_path: Path) -> Path:
    """The repository of a project below the folder of the worker."""
    folder = tmp_path / "repositories" / "parking"
    shutil.copytree(trial_repository, folder)
    return folder


async def _project(api: httpx.AsyncClient, **fields: Any) -> str:
    answer = await api.post("/api/projects", json={"notices": False} | fields)
    assert answer.status_code == 201, answer.text
    return f"/api/projects/{answer.json()['id']}"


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


async def test_the_archive_of_a_project_holds_its_repository(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, commit_file: Any
) -> None:
    # It travels in more than one part, and packing does not make it smaller.
    large = secrets.token_hex(FILE_PART)
    commit = commit_file(folder, "large.txt", large)
    (folder / "draft.txt").write_text("nobody committed this")
    project = await _project(api, name="parking", repository="parking")
    async with run_worker(_no_model, folder, repositories=folder.parent):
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


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"repository": "other"}, "other"),
        ({"repository": "parking", "remote": REMOTE}, "fetched"),
    ],
)
async def test_a_person_hears_why_there_is_no_repository(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    folder: Path,
    fields: dict[str, str],
    reason: str,
) -> None:
    project = await _project(api, name="parking", **fields)
    async with run_worker(_no_model, folder, repositories=folder.parent):
        pack = await _packed(api, project)
    assert pack["state"] == "failed"
    assert reason in pack["reason"]
    assert str(folder.parent) not in pack["reason"]
    answer = await api.get(f"{project}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        names = [one for one in archive.namelist() if one.startswith("repository/")]
    assert names == []

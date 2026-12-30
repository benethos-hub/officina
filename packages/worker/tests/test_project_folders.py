"""An agent reads the folders that a person keeps for its project."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.shared.folders import Folders
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.files import list_folder, read_file
from benethos_officina_worker.tools.surroundings import Surroundings

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]


async def _names() -> tuple[str, ...]:
    return ("plans", "gone")


@dataclass
class Context:
    """All that the tools take from the context of a call."""

    deps: Surroundings


def _context(works_in: Path | Parts | None, folders: Folders | None) -> Any:
    no_tree: Any = None
    return Context(Surroundings(works_in, no_tree, folders=folders))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "folders"
    (root / "plans" / "2027").mkdir(parents=True)
    (root / "plans" / "2027" / "fees.txt").write_text("three euros")
    (root / "secret.txt").write_text("secret")
    (root / "other").mkdir()
    return root


async def test_an_agent_reads_a_folder_as_it_is_now(root: Path, tmp_path: Path) -> None:
    (tmp_path / "working-copy").mkdir()
    (tmp_path / "working-copy" / "a.txt").write_text("mine")
    for works_in in (Parts(tmp_path), tmp_path / "working-copy", None):
        context = _context(works_in, Folders(root, _names))
        assert await list_folder(context, place="plans") == "2027/"
        said = await read_file(context, "2027/fees.txt", place="plans")
        assert said == "1\tthree euros"
        if works_in is not None:
            assert await read_file(context, "a.txt") == "1\tmine"
    (root / "plans" / "2027" / "fees.txt").write_text("four euros")
    said = await read_file(context, "2027/fees.txt", place="plans")
    assert said == "1\tfour euros"


@pytest.mark.parametrize(
    ("path", "place", "said"),
    [
        ("../secret.txt", "plans", "outside"),
        ("secret.txt", "..", "There is no place ...*plans, gone"),
        ("secret.txt", "other", "There is no place other"),
        (".", "gone", "This worker has no folder gone"),
        ("a.txt", None, "You have no working directory"),
        ("a.txt", "temp", "You have no workplace"),
    ],
)
async def test_no_name_leads_elsewhere(
    path: str, place: str | None, said: str, root: Path
) -> None:
    context = _context(None, Folders(root, _names))
    for tool in (read_file, list_folder):
        with pytest.raises(ToolFailed, match=said):
            await tool(context, path, place=place)


async def test_an_agent_hears_why_there_is_no_folder(tmp_path: Path) -> None:
    for folders, said in (
        (None, "There is no place plans."),
        (Folders(None, _names), "This worker does not reach the folders"),
    ):
        with pytest.raises(ToolFailed, match=said):
            await list_folder(_context(tmp_path, folders), place="plans")


async def test_a_link_leads_out_of_no_folder(root: Path) -> None:
    try:
        os.symlink(root / "secret.txt", root / "plans" / "link.txt")
        os.symlink(root / "other", root / "gone")
    except OSError:
        pytest.skip("this machine makes no links")
    context = _context(None, Folders(root, _names))
    with pytest.raises(ToolFailed, match="outside"):
        await read_file(context, "link.txt", place="plans")
    with pytest.raises(ToolFailed, match="has no folder gone"):
        await list_folder(context, place="gone")
    # Its size would say something about the file there.
    assert await list_folder(context, place="plans") == "2027/\nlink.txt"


async def test_a_run_reads_the_folders_of_its_project_and_nothing_else(
    open_line: OpenLine, run_worker: RunWorker, root: Path, tmp_path: Path
) -> None:
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    (workdir / "private.txt").write_text("of runs without a project")
    returned: list[str] = []
    told: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        told.append(f"{info.instructions}\n\n{messages[0].parts[0].content}")
        returns = [
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        ]
        if returns:
            returned.extend(returns)
            return ModelResponse([TextPart("Done.")])
        given = {"path": "2027/fees.txt", "place": "plans"}, {"path": "private.txt"}
        return ModelResponse([ToolCallPart("read_file", one) for one in given])

    line = await open_line(name="fees", folders=["plans"])
    await line.enter("Read.")
    async with run_worker(answer, workdir, folders=root):
        assert await line.ended() == ["finished"]
    assert returned[0] == "1\tthree euros"
    # Without a repository the folder of the worker is none of this project.
    assert "You have no working directory" in returned[1]
    assert "- Folders: plans." in told[0]
    assert "This project has no repository." in told[0]

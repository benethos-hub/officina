"""A worker moves the branch that threads start from forward to a result."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from agent_xt_agents.copies.bringing_in import Brought, bring_in
from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.copies.repositories import Repositories
from agent_xt_agents.turns.closing import bring_result_in
from agent_xt_common.messaging.turns import BringIn, BroughtIn, Source

Git = Callable[..., str]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
CommitFile = Callable[[Path, str, str], str]


@pytest.fixture
def git(trial_repository: Path) -> Git:
    def git(*arguments: str) -> str:
        done = subprocess.run(
            ["git", *arguments],
            cwd=trial_repository,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    return git


@pytest.fixture
def start(git: Git) -> str:
    """The branch that is checked out."""
    return git("rev-parse", "--abbrev-ref", "HEAD")


@pytest.fixture
def work(trial_repository: Path, git: Git, start: str, commit_file: CommitFile) -> str:
    """A commit that follows the start and lies in another branch."""
    git("switch", "--quiet", "--create", "work")
    commit = commit_file(trial_repository, "new.txt", "new")
    git("switch", "--quiet", start)
    return commit


def test_the_start_moves_with_the_files_that_are_checked_out(
    trial_repository: Path, git: Git, start: str, work: str
) -> None:
    for _ in range(2):
        found = bring_in(trial_repository, work, None, with_files=True)
        assert found == Brought(start, "brought_in")
        assert git("rev-parse", start) == work
        assert (trial_repository / "new.txt").read_text() == "new"
        assert git("status", "--short") == ""


def test_a_branch_that_is_checked_out_nowhere_moves_alone(
    trial_repository: Path, git: Git, start: str, work: str
) -> None:
    git("branch", "team/next")
    found = bring_in(trial_repository, work, "team/next", with_files=False)
    assert found == Brought("team/next", "brought_in")
    assert git("rev-parse", "team/next") == work
    assert git("rev-parse", start) != work
    assert not (trial_repository / "new.txt").exists()


def test_a_start_that_has_other_work_stays(
    trial_repository: Path, git: Git, start: str, work: str, commit_file: CommitFile
) -> None:
    other = commit_file(trial_repository, "other.txt", "other")
    found = bring_in(trial_repository, work, start, with_files=True)
    assert found == Brought(start, "beside")
    assert git("rev-parse", start) == other


def test_a_branch_in_which_a_person_works_stays(
    trial_repository: Path, git: Git, start: str, work: str, tmp_path: Path
) -> None:
    before = git("rev-parse", start)
    found = bring_in(trial_repository, work, None, with_files=False)
    assert found == Brought(start, "in_use")
    # Another folder with the branch counts too.
    git("switch", "--quiet", "work")
    git("worktree", "add", "--quiet", str(tmp_path / "beside"), start)
    for with_files in (True, False):
        found = bring_in(trial_repository, work, start, with_files=with_files)
        assert found == Brought(start, "in_use")
    assert git("rev-parse", start) == before


@pytest.mark.parametrize("ignored", [True, False])
def test_a_file_of_a_person_is_not_written_over(
    ignored: bool, trial_repository: Path, git: Git, start: str, work: str
) -> None:
    before = git("rev-parse", start)
    (trial_repository / "new.txt").write_text("mine")
    if ignored:
        (trial_repository / ".git" / "info").mkdir(exist_ok=True)
        (trial_repository / ".git" / "info" / "exclude").write_text("new.txt")
    found = bring_in(trial_repository, work, None, with_files=True)
    assert found == Brought(start, "in_use")
    assert git("rev-parse", start) == before
    assert (trial_repository / "new.txt").read_text() == "mine"


def test_without_a_branch_nothing_can_be_said(
    trial_repository: Path, git: Git, work: str
) -> None:
    with pytest.raises(CopyError, match="has no branch team/next"):
        bring_in(trial_repository, work, "team/next", with_files=True)
    git("switch", "--quiet", "--detach")
    with pytest.raises(CopyError, match="No branch is checked out"):
        bring_in(trial_repository, work, None, with_files=True)


def test_a_worker_gives_up_after_some_attempts(
    trial_repository: Path, start: str, work: str, tmp_path: Path
) -> None:
    folder = tmp_path / "repositories"
    folder.mkdir()
    copies = Copies(Repositories(tmp_path, folder), None)
    source = Source(
        repository="parking", branch=None, commit=work, thread_branch=None, remote=None
    )
    task = BringIn(
        id=uuid4(),
        run_id=uuid4(),
        source=source,
        start_branch=None,
        commit=work,
        with_files=True,
    )
    for attempt in (1, 2):
        with pytest.raises(CopyError, match="no repository"):
            asyncio.run(bring_result_in(copies, task, attempt))
    failed = asyncio.run(bring_result_in(copies, task, 3))
    assert failed == BroughtIn(task=task.id, state="failed", branch=None)
    shutil.copytree(trial_repository, folder / "parking")
    brought = asyncio.run(bring_result_in(copies, task, 1))
    assert brought == BroughtIn(task=task.id, state="brought_in", branch=start)


def _builds_on_the_first(
    messages: list[ModelMessage], info: AgentInfo
) -> ModelResponse:
    """Read the file. Write it when it is not there, or else say what it holds."""
    last = messages[-1].parts[-1]
    if not isinstance(last, ToolReturnPart):
        return ModelResponse([ToolCallPart("read_file", {"path": "fees.txt"})])
    if "There is no file" in str(last.content):
        call = {"path": "fees.txt", "text": "Three euros."}
        return ModelResponse([ToolCallPart("write_file", call)])
    return ModelResponse([TextPart(f"I found: {last.content}")])


async def test_a_thread_finds_the_confirmed_work_of_the_one_before(
    api: httpx.AsyncClient, open_line: OpenLine, run_worker: RunWorker, tmp_path: Path
) -> None:
    for folder in ("repositories", "copies"):
        (tmp_path / folder).mkdir()
    first = await open_line(name="fees", makes_repository=True)
    await first.enter("a", "engineer")
    async with run_worker(
        _builds_on_the_first,
        tmp_path,
        tmp_path / "copies",
        repositories=tmp_path / "repositories",
    ):
        assert await first.ended() == ["finished"]
        closed = await api.post(f"{first.url}/close", json={"take_result": True})
        assert closed.json()["result"]["state"] == "waiting"
        async with asyncio.timeout(20):
            while (found := (await api.get(first.url)).json()["result"])[
                "state"
            ] == "waiting":
                await asyncio.sleep(0.02)
        (run,) = await first.runs()
        assert found == {
            "state": "brought_in",
            "commit": run["commit"],
            "start_branch": "main",
        }
        path = f"/api/projects/{closed.json()['project_id']}/threads"
        other = (await api.post(path, json={"title": "Other"})).json()["id"]
        url = f"/api/threads/{other}/runs"
        await api.post(url, json={"task": "b", "type": "engineer"})
        async with asyncio.timeout(20):
            while (run := (await api.get(url)).json()[0])["answer"] is None:
                await asyncio.sleep(0.02)
    assert run["answer"] == "I found: 1\tThree euros."
    assert run["start_commit"] == found["commit"]
    # A person who opens the folder of the repository sees the work.
    (repository,) = (tmp_path / "repositories").iterdir()
    assert (repository / "fees.txt").read_text() == "Three euros."

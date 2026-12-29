"""A run of a thread starts where the run before it ended."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from agent_xt_agents.copies import reading
from agent_xt_agents.copies.folders import remove_folder

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
CommitFile = Callable[[Path, str, str], str]


@pytest.fixture
def source(trial_repository: Path, tmp_path: Path) -> Path:
    """The repository of the project, below a folder of repositories."""
    source = tmp_path / "repositories" / "parking"
    shutil.copytree(trial_repository, source)
    return source


@pytest.fixture
def copies(tmp_path: Path) -> Path:
    copies = tmp_path / "copies"
    copies.mkdir()
    return copies


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _task(messages: list[ModelMessage]) -> str:
    prompt = messages[0].parts[0]
    assert isinstance(prompt, UserPromptPart)
    return str(prompt.content).rpartition("\n\n")[2]


def _plays(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Do what the task says: ``write NAME TEXT``, ``read NAME`` or ``hand on``."""
    last = messages[-1].parts[-1]
    if isinstance(last, ToolReturnPart):
        return ModelResponse([TextPart(str(last.content))])
    what, _, rest = _task(messages).partition(" ")
    name, _, text = rest.partition(" ")
    match what:
        case "write":
            call = ToolCallPart("write_file", {"path": name, "text": text})
        case "read":
            call = ToolCallPart("read_file", {"path": name})
        case _:
            call = ToolCallPart("spawn_agent", {"type": name, "task": text})
    return ModelResponse([call])


async def _result(line: Any, place: int = -1) -> str:
    data = (await line.events(place))[-1]["data"]
    return str(data.get("result", data.get("message"))["text"])


async def test_a_run_sees_what_the_run_before_it_committed(
    open_line: OpenLine,
    commit_file: CommitFile,
    run_worker: RunWorker,
    source: Path,
    copies: Path,
) -> None:
    begin = commit_file(source, "old.txt", "as committed")
    (source / "old.txt").write_text("not committed")
    line = await open_line(name="parking", repository="parking")
    await line.enter("read old.txt", "reader")
    await line.enter("write new.txt words", "engineer")
    await line.enter("read new.txt", "reader")
    await line.enter("write more.txt words", "engineer")
    async with run_worker(_plays, copies, copies, repositories=source.parent):
        assert await line.ended() == ["finished"] * 4
        assert "as committed" in await _result(line, 0)
        assert "words" in await _result(line, 2)
        # Nothing of the copies is left.
        async with asyncio.timeout(10):
            while list(copies.iterdir()):
                await asyncio.sleep(0.05)
    read, wrote, read_again, wrote_again = await line.runs()
    assert (read["start_branch"], read["start_commit"]) == ("main", begin)
    assert (read["branch"], read["commit"]) == (None, None)
    assert wrote["start_commit"] == begin
    assert _git(source, "rev-parse", wrote["branch"]) == wrote["commit"]
    # A run that left no branch changes nothing for the next one.
    for one in (read_again, wrote_again):
        assert one["start_branch"] == wrote["branch"]
        assert one["start_commit"] == wrote["commit"]
    files = _git(source, "ls-tree", "--name-only", wrote_again["branch"]).splitlines()
    assert {"old.txt", "new.txt", "more.txt"} <= set(files)
    assert (source / "old.txt").read_text() == "not committed"


async def test_all_agents_of_a_run_start_at_one_commit(
    open_line: OpenLine,
    commit_file: CommitFile,
    run_worker: RunWorker,
    source: Path,
    copies: Path,
) -> None:
    begin = commit_file(source, "a.txt", "before")

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) == 1 and "hand on" in _task(messages):
            # The first agent has begun. A person goes on in the repository.
            commit_file(source, "a.txt", "after")
            calls = [
                ToolCallPart("spawn_agent", {"type": kind, "task": "read a.txt"})
                for kind in ("reader", "engineer")
            ]
            return ModelResponse([*calls])
        if len(messages) > 1 and "hand on" in _task(messages):
            told = [str(one.content) for one in messages[-1].parts]
            return ModelResponse([TextPart(" ".join(told))])
        return _plays(messages, info)

    types = source.parent.parent
    line = await open_line(name="parking", repository="parking")
    await line.enter("hand on", "lead")
    async with run_worker(answer, types, copies, repositories=source.parent):
        assert await line.ended() == ["finished"]
    result = await _result(line)
    assert result.count("before") == 2
    assert "after" not in result
    (run,) = await line.runs()
    assert run["start_commit"] == begin


async def test_a_thread_starts_at_the_branch_that_the_project_names(
    open_line: OpenLine,
    commit_file: CommitFile,
    run_worker: RunWorker,
    source: Path,
    copies: Path,
) -> None:
    _git(source, "switch", "--quiet", "--create", "team/next")
    commit = commit_file(source, "next.txt", "of the team")
    _git(source, "switch", "--quiet", "main")
    named = await open_line(name="one", repository="parking", start_branch="team/next")
    # A folder of branches has this name, and no branch.
    gone = await open_line(name="two", repository="parking", start_branch="team")
    for line in (named, gone):
        await line.enter("read next.txt", "reader")
    async with run_worker(_plays, copies, copies, repositories=source.parent):
        assert await named.ended() == ["finished"]
        assert await gone.ended() == ["failed"]
    assert "of the team" in await _result(named)
    (run,) = await named.runs()
    assert (run["start_branch"], run["start_commit"]) == ("team/next", commit)
    assert await _result(gone) == (
        "The run starts at the branch team. The repository parking has no such branch."
    )


async def test_files_that_could_not_be_removed_are_removed_later(
    open_line: OpenLine,
    run_worker: RunWorker,
    source: Path,
    copies: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed = asyncio.Event()

    def fails_once(folder: Path) -> None:
        if folder.suffix == ".removed" and not failed.is_set():
            failed.set()
            raise PermissionError
        remove_folder(folder)

    monkeypatch.setattr(reading, "remove_folder", fails_once)
    line = await open_line(name="parking", repository="parking")
    await line.enter("read README.md", "reader")
    async with run_worker(_plays, copies, copies, repositories=source.parent):
        async with asyncio.timeout(20):
            await failed.wait()
            assert len(list(copies.iterdir())) == 1
            while list(copies.iterdir()):
                await asyncio.sleep(0.05)


async def _thread_branches(line: Any, place: int) -> list[tuple[str, str]]:
    """Return what became of the branch of the thread for each stored branch."""
    stored = [one for one in await line.events(place) if one["kind"] == "branch_stored"]
    threads = [one["data"]["thread"] for one in stored]
    return [(one["branch"], one["outcome"]) for one in threads]


async def test_the_branch_of_a_thread_moves_with_every_run(
    open_line: OpenLine,
    commit_file: CommitFile,
    run_worker: RunWorker,
    source: Path,
    copies: Path,
) -> None:
    line = await open_line(name="parking", repository="parking", lasting_branches=True)
    lasting = "agent-xt/parking/count"
    async with run_worker(_plays, copies, copies, repositories=source.parent):
        for name in ("one.txt", "two.txt"):
            await line.enter(f"write {name} words", "engineer")
            assert set(await line.ended()) == {"finished"}
            assert (
                _git(source, "rev-parse", lasting) == (await line.runs())[-1]["commit"]
            )
        # A person goes on with the branch between two runs.
        _git(source, "switch", "--quiet", lasting)
        commit = commit_file(source, "person.txt", "of a person")
        _git(source, "switch", "--quiet", "main")
        await line.enter("read person.txt", "reader")
        assert set(await line.ended()) == {"finished"}
    assert await _thread_branches(line, 0) == [(lasting, "moved")]
    assert await _thread_branches(line, 1) == [(lasting, "moved")]
    first, second, third = await line.runs()
    assert first["start_branch"] == "main"
    assert (second["start_branch"], second["start_commit"]) == (
        lasting,
        first["commit"],
    )
    assert (third["start_branch"], third["start_commit"]) == (lasting, commit)
    assert "of a person" in await _result(line)


async def test_the_second_agent_of_a_run_leaves_its_work_beside_the_branch(
    open_line: OpenLine, run_worker: RunWorker, source: Path, copies: Path
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if "hand on" not in _task(messages):
            return _plays(messages, info)
        if len(messages) > 1:
            return ModelResponse([TextPart("Both are done.")])
        tasks = ("write a.txt words", "write b.txt words")
        return ModelResponse(
            [
                ToolCallPart("spawn_agent", {"type": "engineer", "task": task})
                for task in tasks
            ]
        )

    line = await open_line(name="parking", repository="parking", lasting_branches=True)
    lasting = "agent-xt/parking/count"
    await line.enter("hand on", "lead")
    async with run_worker(answer, copies, copies, repositories=source.parent):
        assert await line.ended() == ["finished"]
    assert await _thread_branches(line, 0) == [(lasting, "moved"), (lasting, "beside")]
    stored = [one for one in await line.events() if one["kind"] == "branch_stored"]
    commits = [one["data"]["commit"] for one in stored]
    # The work of both is in the repository.
    assert [_git(source, "rev-parse", one["data"]["branch"]) for one in stored] == (
        commits
    )
    assert _git(source, "rev-parse", lasting) == commits[0]


async def test_a_second_engineer_goes_on_with_the_work_of_the_first(
    open_line: OpenLine, run_worker: RunWorker, source: Path, copies: Path
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if "hand on" not in _task(messages):
            return _plays(messages, info)
        match [str(one.content) for one in _returned(messages)]:
            case []:
                call = {"type": "engineer", "task": "write a.txt words"}
            case [_]:
                call = {"type": "reader", "task": "read README.md"}
            case [first, _]:
                known = first.removeprefix("The agent ").partition(" ")[0]
                call = {"type": "engineer", "task": "write b.txt words"}
                call["begin_from"] = known
            case _:
                return ModelResponse([TextPart("Both are done.")])
        return ModelResponse([ToolCallPart("spawn_agent", call)])

    line = await open_line(name="parking", repository="parking", lasting_branches=True)
    lasting = "agent-xt/parking/count"
    await line.enter("hand on", "lead")
    async with run_worker(answer, copies, copies, repositories=source.parent):
        assert await line.ended() == ["finished"]
    assert await _thread_branches(line, 0) == [(lasting, "moved"), (lasting, "moved")]
    (run,) = await line.runs()
    assert _git(source, "rev-parse", lasting) == run["commit"]
    files = _git(source, "ls-tree", "--name-only", run["commit"]).splitlines()
    assert {"a.txt", "b.txt"} <= set(files)


def _returned(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    return [
        part
        for one in messages
        for part in one.parts
        if isinstance(part, ToolReturnPart)
    ]


async def test_a_branch_of_a_thread_that_a_person_works_on_stays(
    open_line: OpenLine, run_worker: RunWorker, source: Path, copies: Path
) -> None:
    line = await open_line(name="parking", repository="parking", lasting_branches=True)
    lasting = "agent-xt/parking/count"
    async with run_worker(_plays, copies, copies, repositories=source.parent):
        await line.enter("write one.txt words", "engineer")
        assert await line.ended() == ["finished"]
        _git(source, "switch", "--quiet", lasting)
        await line.enter("write two.txt words", "engineer")
        assert set(await line.ended()) == {"finished"}
    assert await _thread_branches(line, 1) == [(lasting, "in_use")]
    first, second = await line.runs()
    assert _git(source, "rev-parse", lasting) == first["commit"]
    assert _git(source, "rev-parse", second["branch"]) == second["commit"]
    assert _git(source, "status", "--porcelain") == ""

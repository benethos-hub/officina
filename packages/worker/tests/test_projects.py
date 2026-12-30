"""A person leads a project with the example of the repository.

The server, the worker, the check and the containers are real. A stand-in takes
the place of every model.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.descriptions.agent_types import FILE_TOOLS
from benethos_officina_worker.shared.containers import Containers

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]

RECEIPT = '''

def receipt(stay: int) -> str:
    """Return the line for a receipt."""
    hours, rest = divmod(stay, 60)
    euros, cents = divmod(fee(stay), 100)
    return f"{hours}:{rest:02} h, {euros}.{cents:02} EUR"
'''
LAST_LINE = "    return days * MOST_CENTS_PER_DAY + last_day\n"
TASKS = ("Add the function receipt.", "Write notes on it.", "List what is there.")
MESSAGE = "Name the currency too."


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return Path(__file__).resolve().parents[3] / "config"


@pytest.fixture
async def containers(
    api: httpx.AsyncClient, image_for_commands: str
) -> AsyncIterator[Containers]:
    containers = Containers(image_for_commands)
    yield containers
    for run in (await api.get("/api/runs")).json():
        for agent in (await api.get(f"/api/runs/{run['id']}/agents")).json():
            containers.remove(f"officina-{agent['id'].replace('-', '')}")


def _prompts(messages: list[ModelMessage]) -> list[str]:
    """Return what was asked for, first the task and then what persons wrote."""
    return [
        str(part.content)
        for one in messages
        if isinstance(one, ModelRequest)
        for part in one.parts
        if isinstance(part, UserPromptPart)
    ]


class Team:
    """Stands in for the model of the dispatcher, the engineer and the judge.

    The engineer of the second task begins to work when a message is on its way.
    """

    def __init__(self) -> None:
        self.asked = asyncio.Event()
        self.go_on = asyncio.Event()
        # What the dispatcher of each run was given.
        self.given: list[str] = []

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        if info.output_tools:
            verdict = {"reason": "So.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        asked, *written = _prompts(messages)
        task = next(one for one in TASKS if asked.endswith(one))
        if not any(tool.name == "write_file" for tool in info.function_tools):
            return self._dispatch(asked, task, messages)
        turns = sum(isinstance(one, ModelResponse) for one in messages)
        if turns == 0 and task == TASKS[1]:
            self.asked.set()
            await self.go_on.wait()
        calls = _work(task, written)
        if turns < len(calls):
            return ModelResponse([calls[turns]])
        return ModelResponse([TextPart(f"Done: {task}")])

    def _dispatch(
        self, asked: str, task: str, messages: list[ModelMessage]
    ) -> ModelResponse:
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(f"The engineer says so. {task}")])
        self.given.append(asked)
        call = {"type": "engineer", "task": task, "workflow": "change-in-a-repository"}
        return ModelResponse([ToolCallPart("spawn_agent", call)])


def _work(task: str, written: list[str]) -> list[ToolCallPart]:
    """Return the calls of the engineer for a task, one for each answer."""

    def command(text: str) -> ToolCallPart:
        return ToolCallPart("run_command", {"command": text})

    keep = command(f"git add --all && git commit --message '{task}'")
    if task == TASKS[0]:
        change = {"path": "parking.py", "passage": LAST_LINE}
        change["new"] = LAST_LINE + RECEIPT
        return [
            ToolCallPart("change_file", change),
            command("python -m unittest"),
            keep,
        ]
    if task == TASKS[1]:
        # Without the message in its history it would write something else.
        text = "\n".join(["receipt gives one line.", *written]) + "\n"
        return [
            ToolCallPart("read_file", {"path": "parking.py"}),
            ToolCallPart("write_file", {"path": "notes.md", "text": text}),
            keep,
        ]
    return [
        command("cat notes.md > all.txt && grep receipt parking.py >> all.txt"),
        keep,
    ]


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


async def _engineer(api: httpx.AsyncClient, run_id: str) -> str:
    agents = (await api.get(f"/api/runs/{run_id}/agents")).json()
    (engineer,) = [one["id"] for one in agents if one["type"] == "engineer"]
    return str(engineer)


async def test_three_tasks_of_a_thread_build_on_each_other(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    containers: Containers,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    source, copies = tmp_path / "repositories" / "parking", tmp_path / "copies"
    shutil.copytree(trial_repository, source)
    copies.mkdir()
    before = _git(source, "rev-parse", "HEAD")
    line = await open_line(name="parking", repository="parking", lasting_branches=True)
    _, second, _ = [await line.enter(task) for task in TASKS]
    team = Team()
    async with run_worker(team, copies, copies, containers, source.parent):
        async with asyncio.timeout(60):
            await team.asked.wait()
        states = [one["state"] for one in await line.runs()]
        assert states == ["finished", "running", "waiting"]
        url = f"/api/agents/{await _engineer(api, second)}/messages"
        assert (await api.post(url, json={"text": MESSAGE})).status_code == 204
        team.go_on.set()
        assert await line.ended() == ["finished"] * 3
        async with asyncio.timeout(20):
            while list(copies.iterdir()):
                await asyncio.sleep(0.05)

    # The branch of the thread holds the work of all three, in their order.
    branch = line.branch
    log = _git(source, "log", "--reverse", "--format=%s", f"{before}..{branch}")
    assert log.splitlines() == list(TASKS)
    assert _git(source, "show", f"{branch}:notes.md").endswith(MESSAGE)
    everything = _git(source, "show", f"{branch}:all.txt")
    assert MESSAGE in everything
    assert "def receipt(stay: int) -> str:" in everything
    # The working state of the person is as it was.
    assert _git(source, "rev-parse", "HEAD") == before
    assert _git(source, "status", "--short") == ""
    _git(source, "worktree", "add", str(tmp_path / "solved"), branch)
    solved = subprocess.run(
        [sys.executable, "-B", "-m", "unittest"], cwd=tmp_path / "solved", check=False
    )
    assert solved.returncode == 0

    runs = await line.runs()
    assert [one["start_commit"] for one in runs] == [
        before,
        *(one["commit"] for one in runs[:2]),
    ]
    first, _, third = team.given
    assert first == TASKS[0]
    for place, task in enumerate(TASKS[:2], 1):
        assert f"> Run {place}, finished." in third
        assert f"> Its task: {task}" in third
        assert f"> Its answer: The engineer says so. {task}" in third


async def test_a_project_without_a_repository_goes_on_with_what_was_said(
    open_line: OpenLine, run_worker: RunWorker, tmp_path: Path
) -> None:
    tools: set[str] = set()
    given: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tools.update(one.name for one in info.function_tools)
        (asked,) = _prompts(messages)
        if asked == "a part":
            return ModelResponse([TextPart("Nine.")])
        if isinstance(messages[-1].parts[-1], ToolReturnPart):
            return ModelResponse([TextPart("There are nine reasons.")])
        given.append(asked)
        calls = [
            ToolCallPart("spawn_agent", {"type": kind, "task": "a part"})
            for kind in ("engineer", "researcher")
        ]
        return ModelResponse(calls)

    line = await open_line(name="reasons")
    for task in ("Count the reasons.", "Name the best one."):
        await line.enter(task)
    async with run_worker(answer, tmp_path):
        assert await line.ended() == ["finished", "finished"]
    first, second = given
    assert first == "Count the reasons."
    assert "> Its task: Count the reasons." in second
    assert "> Its answer: There are nine reasons." in second
    assert second.endswith("Name the best one.")
    # No agent has a tool for files or for commands.
    assert not tools & FILE_TOOLS
    assert {"spawn_agent", "save_text", "read_project_file"} <= tools
    assert [one["branch"] for one in await line.runs()] == [None, None]

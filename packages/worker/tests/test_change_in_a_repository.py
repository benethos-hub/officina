"""Agents of the example change a repository, from the start to the branch.

The server, the worker, the check and the containers are real. A stand-in takes
the place of every model.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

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

from benethos_officina_worker.shared.containers import Containers

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Call = tuple[str, dict[str, str]]

RECEIPT = '''

def receipt(stay: int) -> str:
    """Return the line for a receipt."""
    hours, rest = divmod(stay, 60)
    euros, cents = divmod(fee(stay), 100)
    return f"{hours}:{rest:02} h, {euros}.{cents:02} EUR"
'''
LAST_LINE = "    return days * MOST_CENTS_PER_DAY + last_day\n"

# Runs one command, and says what came back.
WORKER = """
import sys
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from benethos_officina_worker.command import main

class InOnePart(FunctionModel):
    def request_stream(self, *_, **__):
        raise NotImplementedError

def answer(messages, info):
    if info.output_tools:
        verdict = {"reason": "Fine.", "verdict": "allow"}
        return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
    if len(messages) > 1:
        return ModelResponse([TextPart("done")])
    return ModelResponse([ToolCallPart("run_command", {"command": sys.argv.pop()})])

if __name__ == "__main__":
    command = sys.argv[-1]
    sys.exit(main(sys.argv[1:-1], build_model=lambda *_: InOnePart(answer)))
"""

TASK = "Add the function receipt."


def _run_command(command: str) -> Call:
    return "run_command", {"command": command}


class Team:
    """Stands in for the model of each agent and for the judge.

    ``plays`` holds the calls of each type of agent, one answer after another.
    """

    def __init__(self, unsure_of: str | None = None, **plays: list[list[Call]]) -> None:
        self._plays = plays
        self._unsure_of = unsure_of
        self.judged: list[str] = []
        # What the calls of each type gave back.
        self.said: dict[str, list[str]] = {}

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if info.output_tools:
            request = str(messages[0].parts[0])
            self.judged.append(request)
            unsure = self._unsure_of is not None and self._unsure_of in request
            verdict = {"reason": "So.", "verdict": "unsure" if unsure else "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        tools = {tool.name for tool in info.function_tools}
        kind = "dispatcher"
        if "run_command" in tools:
            kind = "engineer" if "write_file" in tools else "reviewer"
        self.said.setdefault(kind, []).extend(
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        )
        number = sum(isinstance(one, ModelResponse) for one in messages)
        play = self._plays.get(kind, [])
        if number < len(play):
            return ModelResponse([ToolCallPart(*call) for call in play[number]])
        return ModelResponse([TextPart(f"correct, says the {kind}")])


class Place:
    """The repository, the folder for the copies and the containers of a test."""

    def __init__(
        self, repository: Path, copies: Path, image: str, containers: Containers
    ) -> None:
        self.repository, self.copies = repository, copies
        self.image, self.containers = image, containers
        copies.mkdir()

    def git(self, *arguments: str) -> str:
        done = subprocess.run(
            ["git", *arguments],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    def branches(self) -> list[str]:
        form = "--format=%(refname:short)"
        return self.git("branch", "--list", "officina/*", form).splitlines()


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return Path(__file__).resolve().parents[3] / "config"


@pytest.fixture
def place(
    containers: Containers,
    image_for_commands: str,
    trial_repository: Path,
    tmp_path: Path,
) -> Place:
    # The copies do not lie in the folder of the repositories.
    repositories = tmp_path / "repositories"
    repositories.mkdir()
    repository = trial_repository.rename(repositories / trial_repository.name)
    copies = tmp_path / "copies"
    return Place(repository, copies, image_for_commands, containers)


def _container(agent: dict[str, Any]) -> str:
    return f"officina-{agent['id'].replace('-', '')}"


def _is_running(agent: dict[str, Any]) -> bool:
    name = f"name={_container(agent)}"
    done = subprocess.run(
        ["docker", "ps", "--quiet", "--filter", name], capture_output=True, check=True
    )
    return done.stdout != b""


async def _agents(api: httpx.AsyncClient, run_id: str) -> list[dict[str, Any]]:
    return list((await api.get(f"/api/runs/{run_id}/agents")).json())


async def _events(api: httpx.AsyncClient, run_id: str, kind: str) -> list[Any]:
    events = await api.get(f"/api/runs/{run_id}/events", params={"limit": 1000})
    return [one["data"] for one in events.json() if one["kind"] == kind]


async def _until(true: Callable[[], Any]) -> Any:
    """Ask until something is there, and return it."""
    # Each copy takes many calls of Docker, which are slow while all the checks run.
    async with asyncio.timeout(240):
        while not (found := await true()):
            await asyncio.sleep(0.05)
    return found


async def _ended(api: httpx.AsyncClient, run_id: str) -> str:
    async def state() -> str | None:
        now = (await api.get(f"/api/runs/{run_id}")).json()["state"]
        return None if now in {"opened", "running"} else str(now)

    return str(await _until(state))


async def _closed(place: Place) -> None:
    """Wait until no copy is left."""

    async def empty() -> bool:
        return not list(place.copies.iterdir())

    await _until(empty)


async def test_a_task_becomes_a_branch_that_solves_it(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    place: Place,
    tmp_path: Path,
    begin_on: BeginOn,
) -> None:
    change = {"path": "parking.py", "passage": LAST_LINE, "new": LAST_LINE + RECEIPT}
    task = {"task": "Add the function receipt.", "workflow": "change-in-a-repository"}
    team = Team(
        dispatcher=[[("spawn_agent", {"type": "engineer", **task})]],
        engineer=[
            [("read_file", {"path": "README.md"}), _run_command("git status")],
            [_run_command("python -m unittest")],
            [("change_file", change)],
            [_run_command("python -m unittest")],
            [_run_command("git add --all && git commit --message 'Add the receipt'")],
            [("spawn_agent", {"type": "change-reviewer", "task": "Check HEAD."})],
        ],
        reviewer=[
            [_run_command("git show --stat"), _run_command("python -m unittest")]
        ],
    )
    before = place.git("rev-parse", "HEAD")
    run_id = await begin_on(place.repository, TASK)
    async with run_worker(team, place.repository, place.copies, place.containers):
        assert await _ended(api, run_id) == "finished"
        await _closed(place)

    dispatcher, engineer, reviewer = await _agents(api, run_id)
    assert [one["working_copy"] for one in (dispatcher, engineer, reviewer)] == [
        None,
        "own",
        "shared",
    ]
    (branch,) = place.branches()
    assert engineer["branch"] == branch
    # The dispatcher learns the name of the branch.
    assert branch in team.said["dispatcher"][0]
    assert "FAILED" in team.said["engineer"][2]
    assert "exit code 0" in team.said["engineer"][4]
    assert "exit code 0" in team.said["reviewer"][1]

    # The commit of the agent is the only one, and it holds the change alone.
    assert place.git("log", "--format=%s", f"{before}..{branch}") == "Add the receipt"
    assert place.git("diff", "--name-only", before, branch) == "parking.py"
    # A person sees nothing of it in the working state.
    assert place.git("rev-parse", "HEAD") == before
    assert place.git("status", "--short") == ""
    place.git("worktree", "add", str(tmp_path / "solved"), branch)
    solved = subprocess.run(
        [sys.executable, "-B", "-m", "unittest"], cwd=tmp_path / "solved", check=False
    )
    assert solved.returncode == 0

    checked = await _events(api, run_id, "command_checked")
    assert [one["stage"] for one in checked] == [
        *("rules", "rules", "rules", "judge"),
        *("rules", "rules"),
    ]
    assert len(team.judged) == 1
    assert not _is_running(engineer)


@pytest.mark.parametrize("verdict", ["allow", "refuse"])
async def test_a_person_decides_on_a_command(
    verdict: str,
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    place: Place,
    begin_on: BeginOn,
) -> None:
    team = Team(
        "make.sh", engineer=[[_run_command("echo words > made-by-make.sh.txt")]]
    )
    run_id = await begin_on(place.repository, TASK, "engineer")
    async with run_worker(team, place.repository, place.copies, place.containers):

        async def waits() -> Any:
            (agent,) = await _agents(api, run_id)
            return agent if agent["commands"] else None

        agent = await _until(waits)
        (command,) = agent["commands"]
        assert command["command"] == "echo words > made-by-make.sh.txt"
        assert command["reason"] == "So."
        assert not _is_running(agent)
        body = {
            "step": command["step"],
            "call_id": command["call_id"],
            "verdict": verdict,
        }
        await api.post(f"/api/agents/{agent['id']}/verdict", json=body)
        assert await _ended(api, run_id) == "finished"
        await _closed(place)
    assert len(place.branches()) == (verdict == "allow")
    checked = await _events(api, run_id, "command_checked")
    assert [(one["stage"], one["verdict"]) for one in checked] == [
        ("judge", "unsure"),
        ("person", verdict),
    ]
    (said,) = team.said["engineer"]
    assert ("exit code 0" if verdict == "allow" else "A person refused") in said


async def _at_work(api: httpx.AsyncClient, run_id: str) -> dict[str, Any]:
    """Wait until a command has left its mark in the copy of the only agent."""

    async def runs() -> Any:
        (agent,) = await _agents(api, run_id)
        return agent if agent["turn"] and _began(agent) else None

    return dict(await _until(runs))


def _began(agent: dict[str, Any]) -> bool:
    # The type of the agent allows the network, and the container says so.
    name = f"{_container(agent)}-network"
    done = subprocess.run(
        ["docker", "exec", name, "test", "-s", "/workplace/working-copy/began.txt"],
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


async def test_another_worker_goes_on_when_one_is_killed_during_a_command(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    place: Place,
    monkeypatch: pytest.MonkeyPatch,
    begin_on: BeginOn,
) -> None:
    monkeypatch.setenv("OFFICINA_WORKER_COMMAND_IMAGE", place.image)
    folders = (
        *("--workdir", str(place.repository), "--copies", str(place.copies)),
        *("--repositories", str(place.repository.parent)),
    )
    command = "echo began >> began.txt; sleep 2; echo ended >> ended.txt"
    run_id = await begin_on(place.repository, TASK, "engineer")
    process = subprocess.Popen(
        [sys.executable, "-c", WORKER, "work", *folders, command],
        stderr=subprocess.PIPE,
        env=os.environ,
    )
    try:
        agent = await _at_work(api, run_id)
    finally:
        process.kill()
        process.communicate()
    team = Team(engineer=[[_run_command(command)]])
    async with run_worker(team, place.repository, place.copies, place.containers):
        assert await _ended(api, run_id) == "finished"
        await _closed(place)
    (went_on,) = await _events(api, run_id, "agent_went_on")
    assert went_on["reason"] == "worker_lost"
    # The answer of the model was stored, so the same command runs once more.
    (branch,) = place.branches()
    assert place.git("show", f"{branch}:began.txt") == "began\nbegan"
    assert place.git("show", f"{branch}:ended.txt").startswith("ended")
    assert not _is_running(agent)


@pytest.mark.parametrize("workers", [1, 2])
async def test_a_run_is_stopped_during_a_command(
    workers: int,
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    place: Place,
    begin_on: BeginOn,
) -> None:
    # A free worker closes the copy at once. A single one ends the command first.
    seconds = 3 if workers == 1 else 200
    command = f"echo began > began.txt; sleep {seconds}; echo ended > ended.txt"
    team = Team(engineer=[[_run_command(command)], [_run_command("ls")]])
    folders = (place.repository, place.copies, place.containers)
    run_id = await begin_on(place.repository, TASK, "engineer")
    async with run_worker(team, *folders):
        agent = await _at_work(api, run_id)
        await api.post(f"/api/runs/{run_id}/stop")
        assert await _ended(api, run_id) == "stopped"
        if workers == 2:
            async with run_worker(team, *folders):
                await _closed(place)
        await _closed(place)

        async def stored() -> Any:
            return await _events(api, run_id, "branch_stored")

        (data,) = await _until(stored)
    # What was there when it was stopped is kept.
    assert place.git("show", f"{data['branch']}:began.txt") == "began"
    ended = place.git("ls-tree", "--name-only", data["branch"], "ended.txt")
    assert bool(ended) == (workers == 1)
    # The agent never got the result, and its model was asked once.
    assert await _events(api, run_id, "tool_returned") == []
    assert len(await _events(api, run_id, "model_requested")) == 1
    assert not _is_running(agent)

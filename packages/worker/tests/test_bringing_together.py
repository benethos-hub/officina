"""Two confirmed results come together in the branch that new threads start from.

The server, the worker, the types of the example, the check and the containers are real.
A stand-in takes the place of every model.
"""

from __future__ import annotations

import asyncio
import os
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
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.shared.containers import Containers

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Call = tuple[str, dict[str, Any]]
Play = list[Call]

LAST_LINE = "    return days * MOST_CENTS_PER_DAY + last_day\n"
RECEIPT = '''

def receipt(stay: int) -> str:
    """Return the line for a receipt."""
    hours, rest = divmod(stay, 60)
    euros, cents = divmod(fee(stay), 100)
    return f"{hours}:{rest:02} h, {euros}.{cents:02} EUR"
'''
IS_FREE = '''

def is_free(stay: int) -> bool:
    """Say whether a stay costs nothing."""
    return fee(stay) == 0
'''
FEE_TEST = """import unittest

import parking


class FeeTest(unittest.TestCase):
    def test_the_first_hour(self) -> None:
        self.assertEqual(parking.fee(60), 150)
"""

# Runs one command as the agent that brings two results together, and nothing else.
WORKER = """
import sys
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from benethos_officina_worker.command import main

class InOnePart(FunctionModel):
    def request_stream(self, *_, **__):
        raise NotImplementedError

def answer(messages, info):
    # The judge of the command.
    if info.function_tools[0].name == "read_script":
        verdict = {"reason": "Fine.", "verdict": "allow"}
        return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
    return ModelResponse([ToolCallPart("run_command", {"command": sys.argv[-1]})])

if __name__ == "__main__":
    arguments = sys.argv[1:-1]
    sys.exit(main(arguments, build_model=lambda *_: InOnePart(answer)))
"""


def _run(command: str) -> Call:
    return "run_command", {"command": command}


def _add(text: str) -> Call:
    passage = {"path": "parking.py", "passage": LAST_LINE, "new": LAST_LINE + text}
    return "change_file", passage


def _end(tests: str) -> Call:
    said = {"answer": "Both are in.", "start_is_in": True, "tests": tests}
    return "end_joining", said


MERGE = _run("git merge --no-edit officina/start")
TESTS = _run("python -m unittest")


class Team:
    """Stands in for the model of each agent and for the judge.

    ``plays`` holds the calls of each agent, one answer after another. The two engineers
    are known by the task, the others by how they end.
    """

    def __init__(self, **plays: list[Play]) -> None:
        self._plays = plays
        # What the calls of each agent gave back.
        self.said: dict[str, list[str]] = {}

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        ends = {tool.name for tool in info.output_tools}
        if info.function_tools[0].name == "read_script":
            verdict = {"reason": "So.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(*ends, verdict)])
        if "end_joining" in ends:
            who = "integrator"
        elif "end_check" in ends:
            who = "reviewer"
        else:
            who = "first" if "the first" in str(messages[0].parts) else "second"
        self.said.setdefault(who, []).extend(
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        )
        number = sum(isinstance(one, ModelResponse) for one in messages)
        play = self._plays[who]
        if number < len(play):
            return ModelResponse([ToolCallPart(*call) for call in play[number]])
        return ModelResponse([TextPart("done")])


class Yard:
    """A project that moves its start, with the folders of a worker."""

    def __init__(self, api: httpx.AsyncClient, folder: Path, image: str) -> None:
        self.api, self.image = api, image
        self.containers = Containers(image)
        self.repositories, self.copies = folder / "repositories", folder / "copies"
        self.alone = folder / "alone"
        for one in (self.repositories, self.copies, self.alone):
            one.mkdir()
        self.repository = self.repositories / "parking"
        self.project = ""

    def git(self, *arguments: str) -> str:
        done = subprocess.run(
            ["git", *arguments],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    async def open(self, title: str) -> str:
        """Open a thread with one run, and return its path."""
        path = f"/api/projects/{self.project}/threads"
        thread = (await self.api.post(path, json={"title": title})).json()["id"]
        url = f"/api/threads/{thread}"
        task = {"task": f"Do the {title} task.", "type": "engineer"}
        assert (await self.api.post(f"{url}/runs", json=task)).is_success
        return url

    async def runs(self, url: str) -> list[dict[str, Any]]:
        return list((await self.api.get(f"{url}/runs")).json())

    async def ended(self, *urls: str) -> None:
        """Wait until each run has ended well."""

        async def all_ended() -> bool:
            states = [one["state"] for url in urls for one in await self.runs(url)]
            assert not {"failed", "stopped"} & set(states)
            return set(states) == {"finished"}

        await _until(all_ended)

    async def confirm(self, url: str) -> None:
        answer = await self.api.post(f"{url}/close", json={"take_result": True})
        assert answer.is_success

    async def result(self, url: str) -> dict[str, Any]:
        """Wait until the result of a thread is settled, and return the thread."""

        async def settled() -> dict[str, Any] | None:
            thread = dict((await self.api.get(url)).json())
            waits = thread["result"]["state"] in {"waiting", "joining"}
            return None if waits else thread

        return dict(await _until(settled))

    async def both_worked(self) -> tuple[str, str]:
        """Let both threads begin at the same start and end their work."""
        urls = (await self.open("first"), await self.open("second"))
        await self.ended(*urls)
        return urls


async def _until(true: Callable[[], Awaitable[Any]], seconds: float = 60) -> Any:
    """Ask until something is there, and return it."""
    async with asyncio.timeout(seconds):
        while not (found := await true()):
            await asyncio.sleep(0.05)
    return found


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return Path(__file__).resolve().parents[3] / "config"


@pytest.fixture
async def yard(
    api: httpx.AsyncClient,
    image_for_commands: str,
    trial_repository: Path,
    tmp_path: Path,
) -> AsyncIterator[Yard]:
    yard = Yard(api, tmp_path, image_for_commands)
    trial_repository.rename(yard.repository)
    # A person has another branch checked out.
    yard.git("branch", "next")
    fields = {
        "name": "parking",
        "repository": "parking",
        "start_branch": "next",
        "moves_start": True,
        "notices": False,
    }
    answer = await api.post("/api/projects", json=fields)
    yard.project = answer.json()["id"]
    yield yard
    for run in (await api.get("/api/runs")).json():
        for agent in (await api.get(f"/api/runs/{run['id']}/agents")).json():
            yard.containers.remove(_container(agent))


def _container(agent: dict[str, Any]) -> str:
    return f"officina-{agent['id'].replace('-', '')}"


@pytest.fixture
def work(run_worker: RunWorker, yard: Yard) -> RunWorker:
    """Run a worker on the folders of the project."""

    def work(team: Team) -> AbstractAsyncContextManager[asyncio.Event]:
        return run_worker(
            team,
            yard.alone,
            yard.copies,
            yard.containers,
            repositories=yard.repositories,
        )

    return work


async def test_work_in_different_files_comes_together(
    yard: Yard, work: RunWorker
) -> None:
    team = Team(
        first=[[_add(RECEIPT)]],
        second=[[("write_file", {"path": "test_fee.py", "text": FEE_TEST})]],
        integrator=[[MERGE], [TESTS], [_end("passed")]],
    )
    async with work(team):
        first, second = await yard.both_worked()
        await yard.confirm(first)
        assert (await yard.result(first))["result"]["state"] == "brought_in"
        before = yard.git("rev-parse", "next")
        await yard.confirm(second)
        thread = await yard.result(second)
    assert "exit code 0" in team.said["integrator"][1]
    assert (thread["state"], thread["result"]["state"]) == ("closed", "brought_in")
    # Git did the same, so nobody checks it.
    assert [one["purpose"] for one in await yard.runs(second)] == [None, "joining"]
    # The start went forward and holds both, with the tests of the second one.
    assert yard.git("log", "--format=%P", "--max-count=1", "next").count(" ") == 1
    assert yard.git("merge-base", before, "next") == before
    assert "def receipt" in yard.git("show", "next:parking.py")
    assert yard.git("show", "next:test_fee.py") == FEE_TEST.strip()
    # A person sees nothing of it in the working state.
    assert yard.git("rev-parse", "main") != yard.git("rev-parse", "next")
    assert yard.git("status", "--short") == ""


@pytest.mark.parametrize("verdict", ["yes", "no"])
async def test_a_solved_conflict_is_checked_by_a_second_agent(
    verdict: str, yard: Yard, work: RunWorker
) -> None:
    begun = (yard.repository / "parking.py").read_text(encoding="utf-8")
    both = {"path": "parking.py", "text": begun + RECEIPT + IS_FREE}
    checked = {"verdict": verdict, "reason": "I read parking.py."}
    team = Team(
        first=[[_add(RECEIPT)]],
        second=[[_add(IS_FREE)]],
        integrator=[
            [MERGE],
            [("read_file", {"path": "parking.py"})],
            [("write_file", both)],
            [_run("git commit --all --no-edit")],
            [TESTS],
            [_end("passed")],
        ],
        reviewer=[[_run("git show --stat")], [TESTS], [("end_check", checked)]],
    )
    async with work(team):
        first, second = await yard.both_worked()
        await yard.confirm(first)
        await yard.result(first)
        before = yard.git("rev-parse", "next")
        await yard.confirm(second)
        thread = await yard.result(second)
    merged, read, *_, tested = team.said["integrator"]
    assert "CONFLICT" in merged
    assert "<<<<<<<" in read
    assert "exit code 0" in tested
    # The second agent sees what the first one made.
    assert "exit code 0" in team.said["reviewer"][1]
    runs = await yard.runs(second)
    assert [one["purpose"] for one in runs] == [None, "joining", "check"]
    result = thread["result"]
    if verdict == "yes":
        assert (thread["state"], result["state"]) == ("closed", "brought_in")
        text = yard.git("show", "next:parking.py")
        assert "def receipt" in text
        assert "def is_free" in text
        return
    # The thread is open again, and what it needs is said.
    assert (thread["state"], result["state"]) == ("open", "beside")
    assert (result["reason"], result["said"]) == ("refused", "I read parking.py.")
    assert yard.git("rev-parse", "next") == before


async def test_two_results_that_do_not_fit_together_stay_apart(
    yard: Yard, work: RunWorker
) -> None:
    """Git sees no conflict. The tests of one side find the change of the other."""
    price = {
        "path": "parking.py",
        "passage": "CENTS_PER_HOUR = 150",
        "new": "CENTS_PER_HOUR = 200",
    }
    team = Team(
        first=[[("change_file", price)]],
        second=[[("write_file", {"path": "test_fee.py", "text": FEE_TEST})]],
        integrator=[[MERGE], [_run("python -m unittest test_fee")], [_end("failed")]],
    )
    async with work(team):
        first, second = await yard.both_worked()
        await yard.confirm(first)
        await yard.result(first)
        before = yard.git("rev-parse", "next")
        await yard.confirm(second)
        thread = await yard.result(second)
    assert "200 != 150" in team.said["integrator"][1]
    assert (thread["state"], thread["result"]["state"]) == ("open", "beside")
    assert thread["result"]["reason"] == "tests_failed"
    assert yard.git("rev-parse", "next") == before
    # The branch of the work is as the engineer left it.
    (worked, _) = await yard.runs(second)
    assert thread["result"]["commit"] == worked["commit"]


async def test_another_worker_goes_on_when_one_is_lost_while_it_merges(
    yard: Yard, work: RunWorker, monkeypatch: pytest.MonkeyPatch
) -> None:
    team = Team(
        first=[[_add(RECEIPT)]],
        second=[[("write_file", {"path": "test_fee.py", "text": FEE_TEST})]],
        integrator=[[], [TESTS], [_end("passed")]],
    )
    async with work(team):
        first, second = await yard.both_worked()
        await yard.confirm(first)
        await yard.result(first)
    await yard.confirm(second)
    monkeypatch.setenv("OFFICINA_WORKER_COMMAND_IMAGE", yard.image)
    merge = "git merge --no-edit officina/start; echo began > ../temp/began; sleep 2"
    folders = (
        *("--workdir", str(yard.alone)),
        *("--repositories", str(yard.repositories)),
        *("--copies", str(yard.copies)),
    )
    process = subprocess.Popen(
        [sys.executable, "-c", WORKER, "work", *folders, merge],
        stderr=subprocess.PIPE,
        env=os.environ,
    )

    async def merged() -> bool:
        runs = await yard.runs(second)
        if runs[-1]["purpose"] != "joining":
            return False
        agents = await yard.api.get(f"/api/runs/{runs[-1]['id']}/agents")
        return any(_began(one) for one in agents.json())

    try:
        await _until(merged)
    finally:
        process.kill()
        process.communicate()
    async with work(team):
        thread = await yard.result(second)
    runs = await yard.runs(second)
    assert [one["purpose"] for one in runs] == [None, "joining"]
    events = (await yard.api.get(f"/api/runs/{runs[-1]['id']}/events")).json()
    reasons = [
        one["data"]["reason"] for one in events if one["kind"] == "agent_went_on"
    ]
    assert reasons == ["worker_lost"]
    # The merge ran a second time and found nothing left to do.
    assert "Already up to date" in team.said["integrator"][0]
    assert thread["result"]["state"] == "brought_in"
    assert yard.git("rev-list", "--count", "--merges", "next") == "1"


def _began(agent: dict[str, Any]) -> bool:
    # The type of the agent allows the network, and the container says so.
    name = f"{_container(agent)}-network"
    done = subprocess.run(
        ["docker", "exec", name, "test", "-s", "/workplace/temp/began"],
        capture_output=True,
        check=False,
    )
    return done.returncode == 0

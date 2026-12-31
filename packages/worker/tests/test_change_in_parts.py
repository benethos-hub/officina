"""An engineer has the parts of a change built side by side, and no work gets lost.

The server, the workers, the types of the example, the check and the containers are
real. A stand-in takes the place of every model.
"""

from __future__ import annotations

import asyncio
import os
import re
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
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.shared.containers import Containers

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Call = tuple[str, dict[str, Any]]
# What an agent does with one answer: it makes calls, or it ends with a text. A function
# gets the task and what came back after each answer so far.
Step = list[Call] | str | Callable[[list[str]], list[Call]]

BRANCH = re.compile(r"officina/[0-9a-f]{8}/[0-9a-f]{8}")
LAST_LINE = "    return days * MOST_CENTS_PER_DAY + last_day\n"
IN_EUROS = '''

def in_euros(cents: int) -> str:
    """Return an amount with its unit."""
    euros, rest = divmod(cents, 100)
    return f"{euros}.{rest:02} EUR"
'''
RECEIPT = '''

def receipt(stay: int) -> str:
    """Return the line for a receipt."""
    hours, rest = divmod(stay, 60)
    return f"{hours}:{rest:02} h, {in_euros(fee(stay))}"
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
TASK = "Add the receipt, the question for a free stay and a test."
ONE, TWO, THREE = "Add receipt.", "Add is_free.", "Add a test of the fee."
MERGE, REVIEW = "Bring these branches together.", "Check the whole change."

# Runs one command with each answer, and nothing else.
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


def _commit(message: str) -> Call:
    return _run(f"git add --all && git commit --quiet --message '{message}'")


def _add(text: str, behind: str) -> Call:
    passage = {"path": "parking.py", "passage": behind, "new": behind + text}
    return "change_file", passage


def _spawn(kind: str, task: str, workflow: str | None = None) -> Call:
    return "spawn_agent", {"type": kind, "task": task, "workflow": workflow}


def _bring_together(*branches: str) -> list[Call]:
    return [_spawn("package-integrator", f"{' '.join(branches)}\n{MERGE}")]


def _merge(said: list[str]) -> list[Call]:
    """Merge each branch that the task names. In a conflict the lines of both stay."""
    solve = "sed -i '/^<<<<<<<\\|^=======\\|^>>>>>>>/d' parking.py"
    return [
        _run(
            f"for one in {' '.join(BRANCH.findall(said[0]))}; do"
            " git merge --quiet --no-edit $one"
            f" || {{ {solve}; git commit --quiet --all --no-edit; }}; done"
        )
    ]


class Crew:
    """Stands in for the model of each agent and for the judge.

    An agent is known by the end of its task. After its last step it says that it is
    done. The agents in ``held`` give their first answer when ``go_on`` is set.
    """

    def __init__(self, plays: dict[str, list[Step]], *held: str) -> None:
        self._plays = plays
        self._held = held
        self._begun: set[str] = set()
        self.go_on = asyncio.Event()
        # How many answers each agent had from here. It can have others from a worker
        # that was lost.
        self._answers: dict[str, int] = {}
        # What each agent was told and what came back after each of its answers.
        self.said: dict[str, list[str]] = {}

    async def begun(self, number: int) -> None:
        """Wait until so many of the agents that are held have begun."""

        async def all_begun() -> bool:
            return len(self._begun) == number

        await _until(all_begun)

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        if info.function_tools[0].name == "read_script":
            verdict = {"reason": "So.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        said = [_text(one) for one in messages if isinstance(one, ModelRequest)]
        (who,) = [one for one in self._plays if said[0].endswith(one)]
        self.said[who] = said
        if len(said) == 1 and who in self._held:
            self._begun.add(who)
            await self.go_on.wait()
        steps, number = self._plays[who], self._answers.get(said[0], 0)
        self._answers[said[0]] = number + 1
        step = steps[number] if number < len(steps) else "Done."
        if callable(step):
            step = step(said)
        if isinstance(step, str):
            return ModelResponse([TextPart(step)])
        return ModelResponse([ToolCallPart(*call) for call in step])


def _text(request: ModelRequest) -> str:
    return "\n\n".join(
        str(one.content)
        for one in request.parts
        if isinstance(one, ToolReturnPart | UserPromptPart)
    )


async def _until(true: Callable[[], Awaitable[Any]]) -> Any:
    """Ask until something is there, and return it."""
    # Each copy takes many calls of Docker, which are slow while all the checks run.
    async with asyncio.timeout(480):
        while not (found := await true()):
            await asyncio.sleep(0.05)
    return found


class Site:
    """The repository, the folder for the copies and the run of a test."""

    def __init__(
        self,
        api: httpx.AsyncClient,
        repository: Path,
        copies: Path,
        containers: Containers,
        run_worker: RunWorker,
        begin_on: BeginOn,
    ) -> None:
        self.api, self.repository, self.copies = api, repository, copies
        self._containers, self._run_worker = containers, run_worker
        self._begin_on = begin_on
        copies.mkdir()
        self._run = ""

    def worker(self, crew: Crew) -> AbstractAsyncContextManager[asyncio.Event]:
        """Run a worker. It has one agent at a time."""
        return self._run_worker(crew, self.repository, self.copies, self._containers)

    async def start(self, kind: str = "engineer", task: str = TASK) -> None:
        self._run = await self._begin_on(self.repository, task, kind)

    async def finished(self) -> None:
        """Wait until the run has finished and no copy is left."""

        async def at_rest() -> bool:
            state = (await self.api.get(f"/api/runs/{self._run}")).json()["state"]
            assert state in {"opened", "running", "finished"}
            return state == "finished" and not list(self.copies.iterdir())

        await _until(at_rest)

    async def agents(self) -> list[dict[str, Any]]:
        return list((await self.api.get(f"/api/runs/{self._run}/agents")).json())

    async def events(self, *kinds: str) -> list[dict[str, Any]]:
        path, most = f"/api/runs/{self._run}/events", {"limit": 1000}
        events = (await self.api.get(path, params=most)).json()
        return [one for one in events if one["kind"] in kinds]

    def git(self, *arguments: str) -> str:
        done = subprocess.run(
            ["git", *arguments],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    def branches(self) -> set[str]:
        form = "--format=%(refname:short)"
        return set(self.git("branch", "--list", "officina/*", form).splitlines())


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return Path(__file__).resolve().parents[3] / "config"


@pytest.fixture
def site(
    api: httpx.AsyncClient,
    trial_repository: Path,
    tmp_path: Path,
    containers: Containers,
    run_worker: RunWorker,
    begin_on: BeginOn,
) -> Site:
    # The copies do not lie in the folder of the repositories.
    repositories = tmp_path / "repositories"
    repositories.mkdir()
    repository = trial_repository.rename(repositories / trial_repository.name)
    copies = tmp_path / "copies"
    return Site(api, repository, copies, containers, run_worker, begin_on)


def _plays(*packages: str) -> dict[str, list[Step]]:
    """Packages that use one function. Two of them add to the same place."""
    # Without the commit of the engineer a builder would not find this line.
    last = IN_EUROS.splitlines(keepends=True)[-1]
    test = {"path": "test_fee.py", "text": FEE_TEST}
    return {
        TASK: [
            [_add(IN_EUROS, LAST_LINE)],
            [_commit("Add in_euros")],
            [_spawn("builder", one) for one in packages],
            lambda said: _bring_together(*BRANCH.findall(said[3])),
            [_spawn("change-reviewer", REVIEW)],
        ],
        ONE: [[_add(RECEIPT, last)], [_commit("Add receipt")]],
        TWO: [[_add(IS_FREE, last)], [_commit("Add is_free")]],
        THREE: [[("write_file", test)], [_commit("Test the fee")]],
        MERGE: [_merge, [_run("python -m unittest")]],
        REVIEW: [[_run("git log --oneline")]],
    }


async def test_three_builders_work_at_once_and_their_work_comes_together(
    site: Site,
) -> None:
    packages = (ONE, TWO, THREE)
    crew = Crew(_plays(*packages), *packages)
    await site.start()
    async with site.worker(crew), site.worker(crew), site.worker(crew):
        await crew.begun(3)
        assert await site.events("branch_stored", "agent_finished") == []
        crew.go_on.set()
        await site.finished()
    engineer, *others = await site.agents()
    assert [(one["type"], one["working_copy"]) for one in others] == [
        *[("builder", "own")] * 3,
        ("package-integrator", "shared"),
        ("change-reviewer", "shared"),
    ]
    # Each commit has its own name still, so nothing was rebased.
    assert site.branches() == {engineer["branch"]}
    range_ = f"HEAD..{engineer['branch']}"
    commits = site.git("log", "--no-merges", "--format=%s", range_).splitlines()
    assert sorted(commits) == [
        "Add in_euros",
        "Add is_free",
        "Add receipt",
        "Test the fee",
    ]
    content = site.git("show", f"{engineer['branch']}:parking.py")
    for name in ("in_euros", "receipt", "is_free"):
        assert content.count(f"def {name}(") == 1
    assert "<<<<" not in content
    assert "CONFLICT" in crew.said[MERGE][1]
    assert "exit code 0" in crew.said[MERGE][2]
    # Everything is merged, so nobody is told of a branch and none is left.
    assert await site.events("agent_reminded", "branch_left") == []


async def test_the_work_of_a_builder_that_failed_lies_beside_the_change(
    site: Site,
) -> None:
    def fails(_: list[str]) -> list[Call]:
        raise RuntimeError("The model is gone.")

    def answers(said: list[str]) -> list[Call]:
        found = re.search(r"The agent (\S+) has a question", said[3])
        assert found is not None
        return [("answer_agent", {"agent_id": found[1], "answer": "In euros."})]

    plays = _plays(ONE, TWO)
    begin, commit, hand_out, *_ = plays[TASK]
    plays[TASK] = [
        *(begin, commit, hand_out, answers),
        # It has forgotten that nothing is merged yet.
        "All of it is in.",
        lambda said: _bring_together(*BRANCH.findall(said[4])),
        "The branch of the agent that failed stays out.",
    ]
    ask = ("ask_above", {"question": "In which unit?", "tried": "I read it."})
    plays[ONE].insert(0, [ask])
    plays[TWO].append(fails)
    crew = Crew(plays)
    await site.start()
    async with site.worker(crew), site.worker(crew):
        await site.finished()
    engineer, *others = await site.agents()
    by_task = {str(one["task"]): one for one in others}
    asked, failed = by_task[ONE], by_task[TWO]
    assert (asked["state"], failed["state"]) == ("finished", "failed")
    # The answer of the one that failed names its branch, and it is there by then.
    assert BRANCH.findall(crew.said[TASK][3]) == [failed["branch"]]
    # The engineer hears once what is not in its work, and has one of the two merged.
    (reminded,) = await site.events("agent_reminded")
    assert reminded["agent_id"] == engineer["id"]
    named = set(BRANCH.findall(reminded["data"]["text"]["text"]))
    assert named == {asked["branch"], failed["branch"]}
    (left,) = await site.events("branch_left")
    assert (left["agent_id"], left["data"]["origin"]) == (engineer["id"], None)
    assert left["data"]["branch"] == failed["branch"]
    # The change holds the rest, and the work of the one that failed is there too.
    assert site.branches() == {engineer["branch"], failed["branch"]}
    content = site.git("show", f"{engineer['branch']}:parking.py")
    assert "def receipt(" in content
    assert "def is_free(" not in content
    assert "def is_free(" in site.git("show", f"{failed['branch']}:parking.py")


async def test_another_worker_goes_on_with_a_package_when_one_is_lost(
    site: Site, image_for_commands: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def lost() -> dict[str, Any] | None:
        """Return the builder in whose copy the command has left its mark."""
        for one in await site.agents():
            # The commands of these agents have a network, so theirs is this container.
            name = f"officina-{one['id'].replace('-', '')}-network"
            mark = "/workplace/working-copy/began.txt"
            asked = ["docker", "exec", name, "test", "-s", mark]
            # In a thread, so that the other worker can say meanwhile that it works.
            done = await asyncio.to_thread(subprocess.run, asked, capture_output=True)
            if done.returncode == 0:
                return one
        return None

    monkeypatch.setenv("OFFICINA_WORKER_COMMAND_IMAGE", image_for_commands)
    folders = (
        *("--workdir", str(site.repository), "--copies", str(site.copies)),
        *("--repositories", str(site.repository.parent)),
    )
    # It takes long the first time, so that the process does not run it twice.
    command = "echo began >> began.txt; [ $(wc -l < began.txt) -gt 1 ] || sleep 120"
    crew = Crew(_plays(ONE, TWO), ONE, TWO)
    await site.start()
    async with site.worker(crew):
        # The worker has one builder, so the other one is left for this process.
        await crew.begun(1)
        process = subprocess.Popen(
            [sys.executable, "-c", WORKER, "work", *folders, command],
            stderr=subprocess.PIPE,
            env=os.environ,
        )
        try:
            builder = await _until(lost)
        finally:
            process.kill()
            process.communicate()
        crew.go_on.set()
        await site.finished()
    went_on = await site.events("agent_went_on")
    reasons = {one["agent_id"]: one["data"]["reason"] for one in went_on}
    assert reasons[builder["id"]] == "worker_lost"
    engineer = (await site.agents())[0]
    # The command ran once more, and the rest of the package came after it.
    marks = site.git("show", f"{engineer['branch']}:began.txt")
    assert marks.splitlines() == ["began", "began"]
    content = site.git("show", f"{engineer['branch']}:parking.py")
    assert "def receipt(" in content
    assert "def is_free(" in content
    assert await site.events("branch_left") == []


async def test_a_design_reaches_the_builder_and_the_work_comes_back_up(
    site: Site,
) -> None:
    whole, plan, build = "Say which stays are free.", "Design it.", "Build the design."
    path, design = "docs/designs/free-stays.md", "A stay is free when its fee is 0."

    def take_over(said: list[str]) -> list[Call]:
        (branch,) = BRANCH.findall(said[-1])
        return [_run(f"git merge --quiet --no-edit {branch}")]

    crew = Crew(
        {
            whole: [[_spawn("architect", plan, "change-with-a-design")]],
            plan: [
                [("write_file", {"path": path, "text": f"{design}\n"})],
                [_commit("Design the free stays")],
                [_spawn("engineer", build, "change-in-parts")],
                take_over,
            ],
            build: [[_run(f"cat {path}")], [_spawn("builder", TWO)], take_over],
            TWO: [
                [_run(f"cat {path}")],
                [_add(IS_FREE, LAST_LINE)],
                [_commit("Add is_free")],
            ],
        }
    )
    await site.start("dispatcher", whole)
    async with site.worker(crew):
        await site.finished()
    agents = await site.agents()
    # Four levels, each one below the one before.
    kinds = ["dispatcher", "architect", "engineer", "builder"]
    assert [(one["type"], one["state"]) for one in agents] == [
        (kind, "finished") for kind in kinds
    ]
    above = [None, *(one["id"] for one in agents[:-1])]
    assert [one["parent_id"] for one in agents] == above
    assert design in crew.said[build][1]
    assert design in crew.said[TWO][1]
    # The work of all of them lies in the one branch of the architect.
    assert site.branches() == {agents[1]["branch"]}
    assert site.git("show", f"{agents[1]['branch']}:{path}") == design
    content = site.git("show", f"{agents[1]['branch']}:parking.py")
    assert "def is_free(" in content
    assert await site.events("agent_reminded", "branch_left") == []

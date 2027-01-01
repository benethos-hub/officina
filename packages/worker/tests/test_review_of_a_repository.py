"""Agents of the example review a repository side by side and leave it as it is.

The server, the worker, the check and the containers are real. A stand-in takes
the place of every model.
"""

from __future__ import annotations

import asyncio
import shutil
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
from running_git import run_git

pytestmark = pytest.mark.example_config

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
Call = tuple[str, dict[str, str]]

NAME = "review-2026-12-30.md"
LIST = "# Review of parking\n\nTwo findings.\n"
TASK = "Your angle is {0}. Your files begin with {0}."
# It ends well only when the other reviewer runs the same at the same time.
MEET = (
    "touch ../temp/{0}.here; for i in $(seq 200); do"
    " test -e ../temp/{1}.here && exit 0; sleep 0.1; done; exit 1"
)
# How many ways lead out of a container. The table begins with one line of names.
WAYS_OUT = "tail -n +2 /proc/net/route | wc -l"


def _run_command(command: str) -> Call:
    return "run_command", {"command": command}


def _spawn(kind: str, task: str, **more: str) -> Call:
    return "spawn_agent", {"type": kind, "task": task, **more}


def _part(angle: str, other: str) -> list[list[Call]]:
    return [
        [("load_skill", {"name": "review"})],
        [
            _run_command(MEET.format(angle, other)),
            _run_command("cat ../skills/review/references/angles.md"),
            _run_command("git stash"),
            _run_command(WAYS_OUT),
        ],
        [("write_in_temp", {"path": f"{angle}-1.md", "text": f"Found by {angle}."})],
    ]


PLAYS: dict[str, list[list[Call]]] = {
    "dispatcher": [
        [
            _spawn(
                "repository-reviewer",
                "Review the repository.",
                workflow="review-a-repository",
            )
        ]
    ],
    "lead": [
        [("load_skill", {"name": "review"})],
        [
            _run_command("git rev-parse --short HEAD"),
            _run_command("python -m unittest"),
            _run_command(WAYS_OUT),
            # A rule knows no such form. The judge allows it, and it gets the network.
            _run_command(f"env {WAYS_OUT}"),
            # A build can leave such a folder.
            _run_command("mkdir parking.egg-info && touch parking.egg-info/PKG-INFO"),
        ],
        [_spawn("part-reviewer", TASK.format(one)) for one in ("security", "bugs")],
        [
            ("list_folder", {"path": ".", "place": "temp"}),
            # The file of each of the two, as its tool named it.
            ("read_file", {"path": "security"}),
            ("read_file", {"path": "bugs"}),
        ],
        [("write_in_temp", {"path": "list.md", "text": LIST})],
        [("save_result", {"path": "list.md", "place": "temp", "name": NAME})],
    ],
    "security": _part("security", "bugs"),
    "bugs": _part("bugs", "security"),
}


class Team:
    """Stands in for the model of each agent and for the judge."""

    def __init__(self) -> None:
        # What the calls of each agent gave back.
        self.said: dict[str, list[str]] = {one: [] for one in PLAYS}
        # What each agent was given with its task.
        self.given: dict[str, str] = {}

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if info.output_tools:
            verdict = {"reason": "So.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        given = str(messages[0].parts[-1].content)
        tools = {tool.name for tool in info.function_tools}
        who = "lead" if "save_result" in tools else "dispatcher"
        if "spawn_agent" not in tools:
            who = "security" if TASK.format("security") in given else "bugs"
        self.given[who] = f"{info.instructions}\n{given}"
        self.said[who] += [
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        ]
        number = sum(isinstance(one, ModelResponse) for one in messages)
        if number < len(PLAYS[who]):
            calls = [self._with_file(*call) for call in PLAYS[who][number]]
            return ModelResponse([ToolCallPart(*call) for call in calls])
        return ModelResponse([TextPart(f"Done, says {who}.")])

    def _with_file(self, tool: str, arguments: dict[str, str]) -> Call:
        """Put the path of a file in the place of the agent that wrote it."""
        if tool != "read_file":
            return tool, arguments
        path, *_ = self.said[arguments["path"]][-1].split()
        return tool, {"path": path}


async def test_a_review_leaves_a_list_and_changes_nothing(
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
    before = run_git(source, "for-each-ref")
    line = await open_line(name="parking", repository="parking")
    project = (await api.get("/api/projects")).json()[0]
    run_id = await line.enter("Review the repository.")
    team = Team()
    # A worker has one agent at a time.
    async with (
        run_worker(team, copies, copies, containers, source.parent),
        run_worker(team, copies, copies, containers, source.parent),
    ):
        assert await line.ended() == ["finished"], team.said

    agents = (await api.get(f"/api/runs/{run_id}/agents")).json()
    assert [(one["type"], one["working_copy"]) for one in agents] == [
        ("dispatcher", None),
        ("repository-reviewer", "own"),
        ("part-reviewer", "shared"),
        ("part-reviewer", "shared"),
    ]
    # Both worked in one container at the same time, and each had the skill there.
    for one in ("security", "bugs"):
        loaded, met, angles, refused, ways_out, _ = team.said[one]
        assert "exit code 0" in met
        assert "# The angles of a review" in angles
        assert "A rule refuses it" in refused
        assert ways_out.endswith("\n0")
        assert "../skills/review" in loaded
    # The one that leads waited for both and went on once, with all that they left.
    kinds = [one["kind"] for one in await line.events(0)]
    assert [kinds.count(one) for one in ("agent_waits", "agent_went_on")] == [2, 2]
    commit, tests, no_way, ways_out, built = team.said["lead"][1:6]
    first, second, folder, *files = team.said["lead"][6:11]
    assert run_git(source, "rev-parse", "--short", "HEAD") in commit
    assert "FAILED" in tests
    # It alone can add what the tests need, and with a command that was judged.
    assert no_way.endswith("\n0")
    assert int(ways_out.splitlines()[-1]) > 0
    assert "exit code 0" in built
    assert "Done, says security." in first
    assert "Done, says bugs." in second
    # Each has a folder of its own there, which is called by the beginning of its id.
    own = {f"agent-{one['id'][:8]}/" for one in agents[2:]}
    assert own == {one for one in folder.splitlines() if one.startswith("agent-")}
    assert files == ["1\tFound by security.", "1\tFound by bugs."]
    # The first agent of the thread was told of the way there.
    assert "review-a-repository" in team.given["dispatcher"]

    (run,) = await line.runs()
    assert [(one["name"], one["copy_of"]) for one in run["files"]] == [(NAME, None)]
    url = f"/api/projects/{project['id']}/files/{NAME}/content"
    assert (await api.get(url)).text == LIST
    # What a command left in the copy is in no branch, and everybody was told so.
    assert (run["commit"], run_git(source, "for-each-ref")) == (None, before)
    for one in ("lead", "security", "bugs"):
        assert "does not count and reaches no branch" in team.given[one]

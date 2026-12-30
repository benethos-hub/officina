"""Agents of the example review a repository side by side and leave it as it is.

The server, the worker, the check and the containers are real. A stand-in takes
the place of every model.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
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
        ],
        [_spawn("part-reviewer", TASK.format(one)) for one in ("security", "bugs")],
        [
            ("list_folder", {"path": ".", "place": "temp"}),
            ("read_file", {"path": "../temp/security-1.md"}),
            ("read_file", {"path": "../temp/bugs-1.md"}),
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
            return ModelResponse([ToolCallPart(*call) for call in PLAYS[who][number]])
        return ModelResponse([TextPart(f"Done, says {who}.")])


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


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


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
    before = _git(source, "rev-parse", "HEAD")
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
        loaded, met, angles, refused, _ = team.said[one]
        assert "exit code 0" in met
        assert "# The angles of a review" in angles
        assert "A rule refuses it" in refused
        assert "../skills/review" in loaded
    # The one that leads waited for both and went on once, with all that they left.
    kinds = [one["kind"] for one in await line.events(0)]
    assert [kinds.count(one) for one in ("agent_waits", "agent_went_on")] == [2, 2]
    commit, tests, first, second, folder, *files = team.said["lead"][1:8]
    assert _git(source, "rev-parse", "--short", "HEAD") in commit
    assert "FAILED" in tests
    assert "Done, says security." in first
    assert "Done, says bugs." in second
    assert "security-1.md" in folder
    assert files == ["1\tFound by security.", "1\tFound by bugs."]
    # The first agent of the thread was told of the way there.
    assert "review-a-repository" in team.given["dispatcher"]

    (run,) = await line.runs()
    assert [(one["name"], one["copy_of"]) for one in run["files"]] == [(NAME, None)]
    url = f"/api/projects/{project['id']}/files/{NAME}/content"
    assert (await api.get(url)).text == LIST
    # The branch of the thread holds no work.
    assert _git(source, "rev-parse", "HEAD") == before
    assert run["commit"] in {None, before}

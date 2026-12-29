"""Agents of one run change files in their copies, through the whole system."""

from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Callable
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
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Script = dict[str, list[list[tuple[str, dict[str, str]]]]]


@pytest.fixture
def copies(tmp_path: Path) -> Path:
    folder = tmp_path / "copies"
    folder.mkdir()
    return folder


class Played:
    """A stand-in for the model. For each task it makes calls, one after another."""

    def __init__(self, script: Script) -> None:
        self._script = script
        # What the last calls of each task gave back.
        self.said: dict[str, list[str]] = {}

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        first = messages[0].parts[0]
        assert isinstance(first, UserPromptPart)
        task = str(first.content)
        returned = [
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        ]
        self.said.setdefault(task, []).extend(returned)
        number = sum(isinstance(one, ModelResponse) for one in messages)
        if number < len(self._script[task]):
            return ModelResponse(
                [ToolCallPart(*call) for call in self._script[task][number]]
            )
        return ModelResponse([TextPart(f"{task} is done")])


async def _run(api: httpx.AsyncClient, kind: str) -> tuple[Any, Any]:
    """Run the task ``root`` until it ends and return the agents and the events."""
    started = await api.post("/api/runs", json={"task": "root", "type": kind})
    run_id = started.json()["id"]
    async with asyncio.timeout(20):
        while (await api.get(f"/api/runs/{run_id}")).json()["state"] not in (
            "finished",
            "failed",
        ):
            await asyncio.sleep(0.02)
    agents = await api.get(f"/api/runs/{run_id}/agents")
    events = await api.get(f"/api/runs/{run_id}/events")
    return agents.json(), events.json()


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _spawn(kind: str, task: str) -> tuple[str, dict[str, str]]:
    return "spawn_agent", {"type": kind, "task": task}


async def test_agents_share_a_copy_or_have_one_of_their_own(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
) -> None:
    look = [("read_file", {"path": "shared.txt"})]
    model = Played(
        {
            "root": [
                [("write_file", {"path": "shared.txt", "text": "one"})],
                [_spawn("change-reviewer", "first"), _spawn("change-reviewer", "next")],
                [_spawn("engineer", "own")],
                look,
            ],
            # Both work in the copy of the root.
            "first": [[("write_file", {"path": "first.txt", "text": "1"})]],
            "next": [look, [("write_file", {"path": "next.txt", "text": "2"})]],
            "own": [
                look,
                [("write_file", {"path": "shared.txt", "text": "other"})],
            ],
        }
    )
    async with (
        run_worker(model, trial_repository, copies),
        run_worker(model, trial_repository, copies),
    ):
        agents, events = await _run(api, "engineer")
    assert [agent["state"] for agent in agents] == ["finished"] * 4
    assert model.said["next"][0] == "1\tone"
    # Its copy holds what the root has committed, and that is nothing.
    assert model.said["own"][0] == "There is no file shared.txt."
    assert model.said["root"][-1] == "1\tone"
    # What the root and the two in its copy did is one branch.
    stored = [event for event in events if event["kind"] == "branch_stored"]
    by_agent = {event["agent_id"]: event["data"] for event in stored}
    assert by_agent.keys() == {agents[0]["id"], agents[3]["id"]}
    root = by_agent[agents[0]["id"]]
    assert root["origin"] is None
    files = _git(trial_repository, "ls-tree", "--name-only", root["branch"])
    assert {"shared.txt", "first.txt", "next.txt"} <= set(files.splitlines())
    assert _git(trial_repository, "show", f"{root['branch']}:shared.txt") == "one"
    # The branch of the one below went into the copy above it, which is told so.
    own = by_agent[agents[3]["id"]]
    assert own["origin"] == agents[0]["id"]
    assert f"stored in the branch {own['branch']}." in model.said["root"][-2]
    # The event comes before the end of the agent.
    kinds = [one["kind"] for one in events if one["agent_id"] == agents[0]["id"]]
    assert kinds[-2:] == ["branch_stored", "agent_finished"]
    # The working state of the person is as it was, and the copies are gone.
    assert _git(trial_repository, "status", "--short") == ""
    assert list(copies.iterdir()) == []


async def test_an_agent_fails_with_a_reason_when_there_is_no_copy(
    api: httpx.AsyncClient, run_worker: RunWorker, trial_repository: Path
) -> None:
    async with run_worker(Played({}), trial_repository):
        (agent,), events = await _run(api, "engineer")
    assert agent["state"] == "failed"
    assert events[-1]["data"]["error"] == "CopyError"
    assert events[-1]["data"]["message"]["text"] == (
        "This worker has no folder for working copies."
    )

"""The runs of a thread build on each other through the whole system."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]


async def _entered(api: httpx.AsyncClient, path: str, body: dict[str, Any]) -> str:
    answer = await api.post(path, json=body)
    assert answer.status_code == 201, answer.text
    return str(answer.json()["id"])


async def _all_ended(api: httpx.AsyncClient, thread: str) -> list[str]:
    async with asyncio.timeout(20):
        while True:
            runs = (await api.get(f"/api/threads/{thread}/runs")).json()
            states = [str(one["state"]) for one in runs]
            if not {"waiting", "opened", "running"} & set(states):
                return states
            await asyncio.sleep(0.02)


async def test_a_run_knows_what_the_runs_before_it_did(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    prompts: list[str] = []
    instructions: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompt = messages[0].parts[0]
        assert isinstance(prompt, UserPromptPart)
        if len(messages) > 1:
            return ModelResponse([TextPart("There are 7 cars.")])
        prompts.append(str(prompt.content))
        instructions.append(str(info.instructions))
        if prompts[-1].endswith("part"):
            return ModelResponse([TextPart("done")])
        call = {"type": "helper", "task": "part"}
        return ModelResponse([ToolCallPart("spawn_agent", call)])

    fields = {"name": "parking", "instructions": "Write English."}
    project = await _entered(api, "/api/projects", fields)
    title = {"title": "Count"}
    thread = await _entered(api, f"/api/projects/{project}/threads", title)
    for task in ("How many cars?", "And bicycles?"):
        await _entered(api, f"/api/threads/{thread}/runs", {"task": task})
    async with run_worker(answer, tmp_path):
        assert await _all_ended(api, thread) == ["finished", "finished"]
        alone = await _entered(api, "/api/runs", {"task": "Alone, part"})
        async with asyncio.timeout(20):
            while len(prompts) < 5:
                await asyncio.sleep(0.02)

    first, child_of_first, second, child_of_second, last = prompts
    # Neither the first run of a thread nor a child gets a record.
    assert first == "How many cars?"
    assert [child_of_first, child_of_second] == ["part", "part"]
    assert "> The thread has the title: Count" in second
    assert "> Run 1, finished." in second
    assert "> Its task: How many cars?" in second
    assert "> Its answer: There are 7 cars." in second
    assert second.endswith("This is your task:\n\nAnd bicycles?")
    # Every agent of the project gets its instructions, and no other one does.
    assert ["Write English." in one for one in instructions] == [True] * 4 + [False]
    assert last == "Alone, part"

    run = (await api.get(f"/api/threads/{thread}/runs")).json()[1]
    started = (await api.get(f"/api/runs/{run['id']}/events")).json()[0]
    assert "How many cars?" in started["data"]["record"]["text"]
    assert started["data"]["task"]["text"] == "And bicycles?"
    started = (await api.get(f"/api/runs/{alone}/events")).json()[0]
    assert started["data"]["record"] is None

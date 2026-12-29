"""The runs of a thread build on each other through the whole system."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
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
OpenLine = Callable[..., Awaitable[Any]]
CommitFile = Callable[[Path, str, str], str]


async def test_a_run_knows_what_the_runs_before_it_did(
    api: httpx.AsyncClient, open_line: OpenLine, run_worker: RunWorker, tmp_path: Path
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

    line = await open_line(name="parking", instructions="Write English.")
    for task in ("How many cars?", "And bicycles?"):
        await line.enter(task)
    async with run_worker(answer, tmp_path):
        assert await line.ended() == ["finished", "finished"]
        started = await api.post("/api/runs", json={"task": "Alone, part"})
        alone = started.json()["id"]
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

    begun = (await line.events())[0]["data"]
    assert "How many cars?" in begun["record"]["text"]
    assert begun["task"]["text"] == "And bicycles?"
    begun = (await api.get(f"/api/runs/{alone}/events")).json()[0]["data"]
    assert begun["record"] is None


async def test_each_project_works_on_its_own_repository(
    open_line: OpenLine,
    commit_file: CommitFile,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    folder, copies = tmp_path / "repositories", tmp_path / "copies"
    copies.mkdir()
    for name in ("parking", "library"):
        shutil.copytree(trial_repository, folder / name)
        commit_file(folder / name, "name.txt", f"This is {name}.")

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(str(last.content))])
        return ModelResponse([ToolCallPart("read_file", {"path": "name.txt"})])

    names = ("parking", "library", "missing")
    lines = [await open_line(name=one, repository=one) for one in names]
    for line in lines:
        await line.enter("Read name.txt.", "reader")
    async with run_worker(answer, tmp_path, copies, repositories=folder):
        states = [await line.ended() for line in lines]
    assert states == [["finished"], ["finished"], ["failed"]]
    parking, library, missing = [(await line.events())[-1]["data"] for line in lines]
    assert "This is parking." in parking["result"]["text"]
    assert "This is library." in library["result"]["text"]
    assert missing["message"]["text"] == (
        "This worker has no repository with the name missing."
    )


async def test_a_project_without_a_repository_works_on_text_alone(
    open_line: OpenLine, run_worker: RunWorker, tmp_path: Path
) -> None:
    tools: list[set[str]] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tools.append({one.name for one in info.function_tools})
        if len(messages) > 1 or len(tools) > 1:
            return ModelResponse([TextPart("done")])
        # Such an agent works in the copy of the one above, which has none here.
        call = {"type": "change-reviewer", "task": "Check it."}
        return ModelResponse([ToolCallPart("spawn_agent", call)])

    line = await open_line(name="reading")
    await line.enter("Think.", "engineer")
    async with run_worker(answer, tmp_path):
        assert await line.ended() == ["finished"]
    above = {"ask_above", "spawn_agent", "answer_agent"}
    assert tools == [above, {"ask_above"}, above]

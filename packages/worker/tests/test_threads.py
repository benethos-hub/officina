"""The runs of a thread build on each other through the whole system."""

from __future__ import annotations

import asyncio
import re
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

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
CommitFile = Callable[[Path, str, str], str]


async def test_a_run_knows_what_the_runs_before_it_did(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    tmp_path: Path,
    begin_on: BeginOn,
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
        alone = await begin_on(tmp_path, "Alone, part")
        async with asyncio.timeout(20):
            while len(prompts) < 5:
                await asyncio.sleep(0.02)

    given = [one.split("\n\nThis is your task:\n\n") for one in prompts]
    tasks = ["How many cars?", "part", "And bicycles?", "part", "Alone, part"]
    assert [task for _, task in given] == tasks
    # Neither the first run of a thread nor a child gets a record. All get the day.
    second = given.pop(2)[0]
    day = r"Today is \w+day, \d{4}-\d\d-\d\d \(UTC\S*\)\."
    assert all(re.fullmatch(day, before) for before, _ in given)
    assert re.search(rf"\n\n{day}\Z", second)
    assert "> The thread has the title: Count" in second
    assert "> Run 1, finished." in second
    assert "> Its task: How many cars?" in second
    assert "> Its answer: There are 7 cars." in second
    # Every agent of the project gets its instructions, and no other one does.
    assert ["Write English." in one for one in instructions] == [True] * 4 + [False]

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


async def test_an_agent_of_a_project_without_a_repository_has_a_folder_for_work(
    open_line: OpenLine, run_worker: RunWorker, trial_repository: Path, tmp_path: Path
) -> None:
    tools: dict[str, set[str]] = {}
    said: list[str] = []
    calls = [
        ToolCallPart("write_file", {"path": "notes.txt", "text": "words"}),
        ToolCallPart("spawn_agent", {"type": "change-reviewer", "task": "Check."}),
    ]

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        name = str(info.instructions).split(".")[0]
        tools[name] = {one.name for one in info.function_tools}
        assert "This project has no repository." in str(info.instructions)
        said.extend(
            part.model_response_str()
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        )
        number = sum(isinstance(one, ModelResponse) for one in messages)
        if "engineer" in name and number < len(calls):
            return ModelResponse([calls[number]])
        if "change-reviewer" in name and not number:
            return ModelResponse([ToolCallPart("read_file", {"path": "notes.txt"})])
        return ModelResponse([TextPart("done")])

    copies = tmp_path / "copies"
    copies.mkdir()
    line = await open_line(name="reading")
    await line.enter("Think.", "engineer")
    await line.enter("Think.", "reader")
    # The folder of the worker is a repository, and it is not touched.
    async with run_worker(answer, trial_repository, copies):
        assert await line.ended() == ["finished", "finished"]
        # The one below works in the same folder. The last word is its result.
        assert said[:2] == ["notes.txt was made.", "1\twords"]
        kinds = {one["kind"] for one in await line.events(1)}
        assert "agent_finished" in kinds
        assert "branch_stored" not in kinds
        async with asyncio.timeout(20):
            while list(copies.iterdir()):
                await asyncio.sleep(0.02)
    assert not (trial_repository / "notes.txt").exists()
    files = {"read_file", "write_file", "change_file", "run_command"}
    assert files <= tools["You are the engineer"]
    # An agent without a folder of its own has no files there.
    tree = {"ask_above", "spawn_agent", "answer_agent"}
    # Its run is not the first one, and it can read the ones before it.
    assert tools["You are the reader"] == tree | {"read_run"}

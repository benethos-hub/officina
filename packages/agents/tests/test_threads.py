"""The runs of a thread build on each other through the whole system."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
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
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]


def _commit(repository: Path, name: str, text: str) -> None:
    """Commit a file as a person would."""
    (repository / name).write_text(text)
    author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")
    for arguments in (("add", name), (*author, "commit", "--quiet", "-m", "Add")):
        subprocess.run(["git", *arguments], cwd=repository, check=True)


async def _entered(api: httpx.AsyncClient, path: str, body: dict[str, Any]) -> str:
    answer = await api.post(path, json=body)
    assert answer.status_code == 201, answer.text
    return str(answer.json()["id"])


async def _thread(api: httpx.AsyncClient, **project: Any) -> str:
    """Enter a project and open a thread in it."""
    project_id = await _entered(api, "/api/projects", project)
    path = f"/api/projects/{project_id}/threads"
    return await _entered(api, path, {"title": "Count"})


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

    thread = await _thread(api, name="parking", instructions="Write English.")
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


async def _answer_of(api: httpx.AsyncClient, thread: str) -> dict[str, Any]:
    """Return what the last event of the last run of a thread says."""
    run = (await api.get(f"/api/threads/{thread}/runs")).json()[-1]
    last = (await api.get(f"/api/runs/{run['id']}/events")).json()[-1]
    return dict(last["data"])


async def test_each_project_works_on_its_own_repository(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    folder = tmp_path / "repositories"
    for name in ("parking", "library"):
        shutil.copytree(trial_repository, folder / name)
        _commit(folder / name, "name.txt", f"This is {name}.")

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            return ModelResponse([TextPart(str(last.content))])
        return ModelResponse([ToolCallPart("read_file", {"path": "name.txt"})])

    names = ("parking", "library", "missing")
    threads = [await _thread(api, name=one, repository=one) for one in names]
    for thread in threads:
        body = {"task": "Read name.txt.", "type": "reader"}
        await _entered(api, f"/api/threads/{thread}/runs", body)
    async with run_worker(answer, tmp_path, repositories=folder):
        states = [await _all_ended(api, one) for one in threads]
    assert states == [["finished"], ["finished"], ["failed"]]
    parking, library, missing = [await _answer_of(api, one) for one in threads]
    assert "This is parking." in parking["result"]["text"]
    assert "This is library." in library["result"]["text"]
    assert missing["message"]["text"] == (
        "This worker has no repository with the name missing."
    )


async def test_a_project_without_a_repository_works_on_text_alone(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    tools: list[set[str]] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tools.append({one.name for one in info.function_tools})
        if len(messages) > 1 or len(tools) > 1:
            return ModelResponse([TextPart("done")])
        # Such an agent works in the copy of the one above, which has none here.
        call = {"type": "change-reviewer", "task": "Check it."}
        return ModelResponse([ToolCallPart("spawn_agent", call)])

    thread = await _thread(api, name="reading")
    body = {"task": "Think.", "type": "engineer"}
    await _entered(api, f"/api/threads/{thread}/runs", body)
    async with run_worker(answer, tmp_path):
        assert await _all_ended(api, thread) == ["finished"]
    above = {"ask_above", "spawn_agent", "answer_agent"}
    assert tools == [above, {"ask_above"}, above]

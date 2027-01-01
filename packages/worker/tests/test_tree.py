"""A parent and its children work through the whole system."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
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

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Answer = Callable[[list[ModelMessage], AgentInfo], Any]


def _spawn(task: str, kind: str = "helper") -> ToolCallPart:
    return ToolCallPart(
        "spawn_agent", {"type": kind, "task": task}, tool_call_id=f"call-{task}"
    )


def _task(messages: list[ModelMessage]) -> str:
    part = messages[0].parts[0]
    assert isinstance(part, UserPromptPart)
    # The day stands before it.
    return str(part.content).rpartition("\n\n")[2]


def _results(messages: list[ModelMessage]) -> dict[str, tuple[str, str]]:
    return {
        part.tool_call_id: (part.outcome, str(part.content))
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }


async def _ended(api: httpx.AsyncClient, run_id: str) -> str:
    async with asyncio.timeout(20):
        while True:
            state = (await api.get(f"/api/runs/{run_id}")).json()["state"]
            if state in ("finished", "failed", "stopped"):
                return str(state)
            await asyncio.sleep(0.02)


@asynccontextmanager
async def _workers(
    run_worker: RunWorker, answer: Answer, folder: Path, count: int
) -> AsyncIterator[None]:
    """Let some workers take tasks until the block ends."""
    done = asyncio.Event()

    async def work() -> None:
        async with run_worker(answer, folder):
            await done.wait()

    async with asyncio.TaskGroup() as group:
        for _ in range(count):
            group.create_task(work())
        try:
            yield
        finally:
            done.set()


async def _run(
    api: httpx.AsyncClient,
    begin_on: BeginOn,
    run_worker: RunWorker,
    answer: Answer,
    folder: Path,
    workers: int = 3,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Run a task with some workers and return its state, agents and events."""
    run_id = await begin_on(folder, "the whole")
    async with _workers(run_worker, answer, folder, workers):
        state = await _ended(api, run_id)
    agents = (await api.get(f"/api/runs/{run_id}/agents")).json()
    events = (await api.get(f"/api/runs/{run_id}/events")).json()
    return state, agents, events


async def test_two_children_work_side_by_side(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    (tmp_path / "a.txt").write_text("words")
    at_work: set[str] = set()
    both = asyncio.Event()
    final: dict[str, tuple[str, str]] = {}

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        task = _task(messages)
        if task != "the whole":
            at_work.add(task)
            if len(at_work) == 2:
                both.set()
            # Ends only when the other one works at the same time.
            await asyncio.wait_for(both.wait(), 10)
            return ModelResponse([TextPart(f"{task} is done")])
        if len(messages) == 1:
            read = ToolCallPart("read_file", {"path": "a.txt"}, tool_call_id="read")
            return ModelResponse([_spawn("one"), read, _spawn("two")])
        final.update(_results(messages))
        return ModelResponse([TextPart("all is done")])

    state, agents, events = await _run(api, begin_on, run_worker, answer, tmp_path)
    assert state == "finished"
    root, *children = agents
    assert [(one["task"], one["parent_id"], one["state"]) for one in children] == [
        ("one", root["id"], "finished"),
        ("two", root["id"], "finished"),
    ]
    ids = {one["task"]: one["id"] for one in children}
    assert final == {
        "read": ("success", "1\twords"),
        "call-one": ("success", f"The agent {ids['one']} has finished:\none is done"),
        "call-two": ("success", f"The agent {ids['two']} has finished:\ntwo is done"),
    }
    of_root = [event for event in events if event["agent_id"] == root["id"]]
    assert [(event["turn"], event["kind"]) for event in of_root] == [
        (1, "agent_started"),
        (1, "model_requested"),
        (1, "model_responded"),
        (1, "tool_called"),
        (1, "tool_called"),
        (1, "tool_called"),
        (1, "tool_returned"),
        (1, "agent_waits"),
        (2, "agent_went_on"),
        (2, "tool_returned"),
        (2, "tool_returned"),
        (2, "model_requested"),
        (2, "model_responded"),
        (2, "agent_finished"),
    ]
    waits = next(event for event in of_root if event["kind"] == "agent_waits")
    calls = [call["call_id"] for call in waits["data"]["calls"]]
    assert calls == ["call-one", "call-two"]


async def test_a_workflow_is_chosen_and_its_text_reaches_the_lead(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    given: dict[str, str] = {}

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        task = _task(messages)
        given[task] = str(info.instructions)
        if task == "the whole" and len(messages) == 1:
            call = {"type": "reader", "task": "lead", "workflow": "read-twice"}
            return ModelResponse([ToolCallPart("spawn_agent", call)])
        return ModelResponse([TextPart("done")])

    state, agents, _ = await _run(
        api, begin_on, run_worker, answer, tmp_path, workers=1
    )
    assert state == "finished"
    assert [agent["type"] for agent in agents] == ["dispatcher", "reader"]
    assert "- read-twice, led by reader: For hard questions." in given["the whole"]
    assert "Read everything twice." not in given["the whole"]
    heading = "It is the workflow read-twice, and all its steps stand here:"
    assert f"{heading}\n\nRead everything twice." in given["lead"]


async def test_a_refused_child_is_told_to_the_model_in_the_same_turn(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    seen: list[dict[str, tuple[str, str]]] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            return ModelResponse([_spawn("one", "writer")])
        seen.append(_results(messages))
        return ModelResponse([TextPart("done alone")])

    state, agents, events = await _run(
        api, begin_on, run_worker, answer, tmp_path, workers=1
    )
    assert state == "finished"
    assert len(agents) == 1
    ((outcome, text),) = seen[0].values()
    assert outcome == "failed"
    assert "You may not spawn an agent of the type writer." in text
    assert {event["turn"] for event in events} == {1}


async def test_an_agent_waits_more_than_once(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        task = _task(messages)
        if task != "the whole":
            if task == "second":
                raise RuntimeError("no answer")
            return ModelResponse([TextPart(f"{task} is done")])
        results = _results(messages)
        if len(results) < 2:
            return ModelResponse([_spawn("second" if results else "first")])
        assert results["call-first"][1].endswith("first is done")
        return ModelResponse([TextPart(results["call-second"][1])])

    state, agents, events = await _run(
        api, begin_on, run_worker, answer, tmp_path, workers=1
    )
    assert state == "finished"
    assert [agent["state"] for agent in agents] == ["finished", "finished", "failed"]
    result = events[-1]["data"]["result"]["text"]
    assert result.endswith("has failed.\nRuntimeError: no answer")


@pytest.mark.parametrize("task", ["", "a" * 16_001], ids=["empty", "long"])
async def test_a_task_for_a_child_that_does_not_fit_is_refused(
    task: str,
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    tmp_path: Path,
    begin_on: BeginOn,
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            call = ToolCallPart("spawn_agent", {"type": "helper", "task": task})
            return ModelResponse([call])
        ((outcome, _),) = _results(messages).values()
        return ModelResponse([TextPart(outcome)])

    state, agents, events = await _run(
        api, begin_on, run_worker, answer, tmp_path, workers=1
    )
    assert (state, len(agents)) == ("finished", 1)
    assert events[-1]["data"]["result"]["text"] == "failed"


async def test_a_question_climbs_three_levels_and_its_answer_comes_back(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        """Each level asks the one above and hands the answer down."""
        task = _task(messages)
        below = {"the whole": "the middle", "the middle": "the part"}.get(task)
        results = [text for _, text in _results(messages).values()]
        last = results[-1] if results else ""
        if last.startswith("The answer to your question:"):
            known = last.partition("\n")[2]
            if below is None:
                return ModelResponse([TextPart(f"It is {known}.")])
            question = next(text for text in results if "has a question" in text)
            child = question.split()[2]
            call = {"agent_id": child, "answer": known}
            return ModelResponse([ToolCallPart("answer_agent", call)])
        if "has finished" in last:
            return ModelResponse([TextPart(last.partition("\n")[2])])
        if below is not None and not results:
            kind = "reader" if below == "the middle" else "helper"
            return ModelResponse([_spawn(below, kind)])
        call = {"question": f"Which colour, asks {task}?", "tried": "I looked."}
        return ModelResponse([ToolCallPart("ask_above", call)])

    run_id = await begin_on(tmp_path, "the whole")
    async with _workers(run_worker, answer, tmp_path, 2), asyncio.timeout(20):
        while True:
            agents = (await api.get(f"/api/runs/{run_id}/agents")).json()
            root = agents[0]
            if root["state"] == "waiting" and root["question"]:
                break
            await asyncio.sleep(0.02)
        assert root["question"].startswith("Which colour, asks the whole?")
        assert [agent["state"] for agent in agents] == ["waiting"] * 3
        url = f"/api/agents/{root['id']}/answer"
        assert (await api.post(url, json={"answer": "blue"})).status_code == 204
        assert await _ended(api, run_id) == "finished"
    events = (await api.get(f"/api/runs/{run_id}/events")).json()
    assert events[-1]["agent_id"] == root["id"]
    assert events[-1]["data"]["result"]["text"] == "It is blue."
    agents = (await api.get(f"/api/runs/{run_id}/agents")).json()
    assert [agent["state"] for agent in agents] == ["finished"] * 3
    assert [agent["question"] for agent in agents] == [None] * 3


async def test_a_worker_drops_a_stopped_run_and_takes_the_next_one(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    asked, stopped = asyncio.Event(), asyncio.Event()
    requests: list[str] = []

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        task = _task(messages)
        requests.append(task)
        if task == "the next":
            return ModelResponse([TextPart("done")])
        asked.set()
        await stopped.wait()
        # After this answer the turn ends, so the child is never spawned.
        return ModelResponse([_spawn("a part")])

    first = await begin_on(tmp_path, "the whole")
    async with _workers(run_worker, answer, tmp_path, 1), asyncio.timeout(20):
        await asked.wait()
        await api.post(f"/api/runs/{first}/stop")
        stopped.set()
        assert await _ended(api, await begin_on(tmp_path, "the next")) == "finished"
    assert await _ended(api, first) == "stopped"
    assert len((await api.get(f"/api/runs/{first}/agents")).json()) == 1
    assert requests == ["the whole", "the next"]


async def test_an_adviser_has_no_tools_and_can_ask_back(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path, begin_on: BeginOn
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        results = [text for _, text in _results(messages).values()]
        if _task(messages) == "Which one?":
            assert [tool.name for tool in info.function_tools] == ["ask_above"]
            if not results:
                call = {"question": "Which ones are there?", "tried": "Nothing."}
                return ModelResponse([ToolCallPart("ask_above", call)])
            assert results[0].endswith("Red and blue.")
            return ModelResponse([TextPart("Take the blue one.")])
        if not results:
            return ModelResponse([_spawn("Which one?", "adviser")])
        if len(results) == 1:
            assert "Which ones are there?" in results[0]
            call = {"agent_id": results[0].split()[2], "answer": "Red and blue."}
            return ModelResponse([ToolCallPart("answer_agent", call)])
        return ModelResponse([TextPart(results[1].partition("\n")[2])])

    state, agents, events = await _run(
        api, begin_on, run_worker, answer, tmp_path, workers=1
    )
    assert state == "finished"
    assert events[-1]["data"]["result"]["text"] == "Take the blue one."
    # What it used stands in the tree.
    assert agents[1]["type"] == "adviser"
    assert agents[1]["input_tokens"] > 0

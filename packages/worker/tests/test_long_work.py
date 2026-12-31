"""An agent works for long: its history begins anew twice on the way.

The server and the workers are real. A stand-in takes the place of the model.
"""

from __future__ import annotations

import asyncio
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
)
from pydantic_ai.models.function import AgentInfo
from pydantic_ai.usage import RequestUsage

from benethos_officina_worker.turns import compacting

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]

LIMIT = 1_000
QUESTION = "Which fee holds?"
ANSWER = "The one of 2027.\nNot the old one."


def _reads(tokens: int) -> ModelResponse:
    call = ToolCallPart("read_file", {"path": "a.txt"})
    return ModelResponse([call], usage=RequestUsage(input_tokens=tokens))


def _calls(tool: str, **given: Any) -> ModelResponse:
    return ModelResponse(
        [ToolCallPart(tool, given)], usage=RequestUsage(input_tokens=10)
    )


def _says(text: str) -> ModelResponse:
    return ModelResponse([TextPart(text)], usage=RequestUsage(input_tokens=10))


class Model:
    """Reads a file until it has to sum up, then asks, then has a part done."""

    def __init__(self) -> None:
        # The first message of each request that is none of a compaction.
        self.begins: dict[str, list[str]] = {"parent": [], "child": []}

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        first, newest = (str(messages[at].parts[-1].content) for at in (0, -1))
        who = "child" if "the part" in first else "parent"
        summaries = first.count("> Summed up")
        if "Write the summary now" in newest:
            number = len(set(self.begins[who]))
            return _says(f"Summed up {who} {number}.")
        self.begins[who].append(first)
        if who == "child":
            return _says("The part is done.") if summaries else _reads(LIMIT)
        if not summaries:
            return _reads(LIMIT)
        if "Summed up parent 2." in first:
            return _says("All is done.")
        # Behind its first mark it asks, spawns an agent and reads the file again.
        return [
            _calls("ask_above", question=QUESTION, tried="Everything."),
            _calls("spawn_agent", type="helper", task="the part"),
            _reads(LIMIT),
        ][sum(isinstance(one, ModelResponse) for one in messages)]


@pytest.fixture(autouse=True)
def limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compacting, "compact_at", lambda _: LIMIT)


async def test_an_agent_goes_on_over_two_marks_and_another_worker(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    (tmp_path / "a.txt").write_text("words")
    model = Model()
    started = await api.post("/api/runs", json={"task": "the whole"})
    run = f"/api/runs/{started.json()['id']}"

    async def agents() -> list[dict[str, Any]]:
        return list((await api.get(f"{run}/agents")).json())

    async def until(reached: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
        async with asyncio.timeout(120):
            while True:
                (root, *_) = await agents()
                if reached(root):
                    return root
                await asyncio.sleep(0.02)

    async with run_worker(model, tmp_path):
        # The server has read every event of the turn then.
        root = await until(lambda one: one["state"] == "waiting")
    # The worker that wrote the first mark is gone. Another one goes on from it.
    answered = await api.post(
        f"/api/agents/{root['id']}/answer", json={"answer": ANSWER}
    )
    assert answered.is_success
    async with run_worker(model, tmp_path):
        root = await until(lambda one: one["state"] in ("finished", "failed"))
    assert root["state"] == "finished"

    answer = await api.get(f"{run}/events", params={"limit": 1000})
    events = answer.json()
    _, child = await agents()
    marks = [one for one in events if one["kind"] == "agent_compacted"]
    assert [one["agent_id"] for one in marks] == [root["id"], child["id"], root["id"]]
    assert events[-1]["data"]["result"]["text"] == "All is done."

    # The parent waited while the history of its child began anew.
    of_root = [one for one in events if one["agent_id"] == root["id"]]
    around = [one for one in of_root if one["position"] < marks[1]["position"]]
    assert around[-1]["kind"] == "agent_waits"
    assert "The part is done." in str(of_root)

    before, after_one, after_two = dict.fromkeys(model.begins["parent"])
    assert all("the whole" in one for one in (before, after_one, after_two))
    assert "Summed up" not in before
    assert "Summed up parent 1." in after_one
    # What a person answered between the marks stands whole behind the second one.
    assert QUESTION not in after_one
    assert QUESTION in after_two
    assert all(line in after_two for line in ANSWER.splitlines())
    assert "Summed up parent 1." not in after_two
    # The new beginning reached each worker as it was stored.
    assert model.begins["parent"].count(after_one) == 3

    # Every request is counted, also over the marks and at both workers.
    asked = [one["data"]["request"] for one in of_root if "request" in one["data"]]
    assert asked == list(range(1, len(asked) + 1))
    assert of_root[-1]["data"]["requests"] == len(asked)


async def test_a_person_has_a_waiting_agent_begin_anew(
    api: httpx.AsyncClient, run_worker: RunWorker, tmp_path: Path
) -> None:
    notes: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        first, newest = (str(messages[at].parts[-1].content) for at in (0, -1))
        if "Write the summary now" in newest:
            notes.append(newest)
            return _says("Summed up.")
        if "> Summed up." in first:
            return _says("All is done.")
        return _calls("ask_above", question=QUESTION, tried="Everything.")

    started = await api.post("/api/runs", json={"task": "the whole"})
    run = f"/api/runs/{started.json()['id']}"

    async def root() -> dict[str, Any]:
        (one,) = (await api.get(f"{run}/agents")).json()
        return dict(one)

    async with run_worker(answer, tmp_path), asyncio.timeout(120):
        while (agent := await root())["question"] is None:
            await asyncio.sleep(0.02)
        path = f"/api/agents/{agent['id']}"
        wish = {"keep": "The number of the invoice."}
        assert (await api.post(f"{path}/compaction", json=wish)).is_success
        # It wakes nobody. The agent does it when it goes on.
        assert (await root())["compaction_wish"]["begun"] is False
        assert notes == []
        said = await api.post(f"{path}/answer", json={"answer": ANSWER})
        assert said.is_success
        while (agent := await root())["state"] not in ("finished", "failed"):
            await asyncio.sleep(0.02)
    assert (agent["state"], agent["compaction_wish"]) == ("finished", None)
    (note,) = notes
    assert wish["keep"] in note
    events = (await api.get(f"{run}/events", params={"limit": 1000})).json()
    (mark,) = (one["data"] for one in events if one["kind"] == "agent_compacted")
    assert (mark["asked_by"], mark["keep"]) == ("person", wish["keep"])

"""A person gives a goal, and the coordinator of the project leads the work.

The server, the worker and the types of the repository are real. A stand-in takes
the place of every model.
"""

from __future__ import annotations

import asyncio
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
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]

GOAL = "We need weekend rates and a report of the takings."
WRONG = "The flat rate is 5 euros."
RIGHT = "The flat rate is 6 euros."
REPORT = "The report is a table."
SENT_BACK = "Send it back. The flat rate is 6 euros."
QUESTION = "Is the flat rate of 5 euros right?"
NOTICES = "The server has these notices for you."


@pytest.fixture
def config_folder() -> Path:
    """The types of the repository, in place of those for tests."""
    return Path(__file__).resolve().parents[3] / "config"


class Yard:
    """A project whose console is used through the API."""

    def __init__(self, api: httpx.AsyncClient, project_id: str) -> None:
        self.api = api
        self.id = project_id

    async def threads(self) -> dict[str, dict[str, Any]]:
        """Return the threads by their short names."""
        listed = await self.api.get(f"/api/projects/{self.id}/threads")
        return {one["short"]: one for one in listed.json()}

    async def runs(self, short: str) -> list[dict[str, Any]]:
        thread = (await self.threads())[short]
        return list((await self.api.get(f"/api/threads/{thread['id']}/runs")).json())

    async def say(self, text: str) -> None:
        console = (await self.threads())["console"]
        url = f"/api/threads/{console['id']}/runs"
        answer = await self.api.post(url, json={"task": text, "let_line_go_on": True})
        assert answer.status_code == 201, answer.text

    async def waiting(self) -> list[dict[str, Any]]:
        listed = await self.api.get("/api/waiting", params={"project": self.id})
        return list(listed.json())

    async def at_rest(self) -> bool:
        """Say whether nothing works and nothing waits in a line."""
        listed = await self.api.get("/api/runs", params={"project": self.id})
        return not {"waiting", "opened", "running"} & {
            one["state"] for one in listed.json()
        }


@pytest.fixture
async def yard(api: httpx.AsyncClient) -> Yard:
    answer = await api.post("/api/projects", json={"name": "parking"})
    assert answer.status_code == 201
    return Yard(api, answer.json()["id"])


async def _until(true: Callable[[], Awaitable[Any]]) -> None:
    # It takes longer while all the checks run.
    async with asyncio.timeout(120):
        while not await true():
            await asyncio.sleep(0.02)


def _asked(messages: list[ModelMessage]) -> str:
    """Return the first text that the model got."""
    first = messages[0]
    assert isinstance(first, ModelRequest)
    (prompt,) = [one for one in first.parts if isinstance(one, UserPromptPart)]
    return str(prompt.content)


def _coordinates(info: AgentInfo) -> bool:
    return any(one.name == "open_thread" for one in info.function_tools)


def _next(
    messages: list[ModelMessage], steps: list[list[ToolCallPart]], last: str
) -> ModelResponse:
    """Return the calls of the next step, or the last text after all of them."""
    done = sum(isinstance(one, ModelResponse) for one in messages)
    return ModelResponse(steps[done] if done < len(steps) else [TextPart(last)])


class Team:
    """Stands in for the model of the coordinator and of those that do the work."""

    def __init__(self) -> None:
        self._both = asyncio.Barrier(2)

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        asked = _asked(messages)
        if not _coordinates(info):
            return ModelResponse([TextPart(await self._work(asked))])
        if asked.endswith(GOAL):
            return _next(messages, [_opened()], "I opened two threads.")
        _, _, notices = asked.partition(NOTICES)
        return _next(messages, _steps_after(notices), "I took note of it.")

    async def _work(self, asked: str) -> str:
        if asked.endswith(RIGHT):
            # The second run of the thread knows what the first one left.
            assert WRONG in asked
            return RIGHT
        # Each of the two goes on when the other one is at work too.
        async with asyncio.timeout(20):
            await self._both.wait()
        return WRONG if asked.endswith("Write the rates.") else REPORT


def _opened() -> list[ToolCallPart]:
    given = (("Rates", "Write the rates."), ("Report", "Write the report."))
    return [
        ToolCallPart("open_thread", {"title": title, "task": task})
        for title, task in given
    ]


def _steps_after(notices: str) -> list[list[ToolCallPart]]:
    """Return what the coordinator does about results that can come together."""
    steps = []
    if REPORT in notices:
        steps.append(
            [ToolCallPart("close_thread", {"thread": "report", "take_result": True})]
        )
    if RIGHT in notices:
        steps.append(
            [ToolCallPart("close_thread", {"thread": "rates", "take_result": False})]
        )
    if WRONG in notices:
        question = {"question": QUESTION, "tried": "I read the thread."}
        task = {"thread": "rates", "task": f"Correct it. {RIGHT}"}
        steps.append([ToolCallPart("ask_above", question)])
        steps.append([ToolCallPart("add_task", task)])
    return steps


async def test_a_goal_becomes_two_threads_and_a_person_sends_a_result_back(
    yard: Yard, run_worker: RunWorker, tmp_path: Path
) -> None:
    team = Team()
    # A worker does one turn at a time, so two threads side by side need two.
    async with run_worker(team, tmp_path), run_worker(team, tmp_path):
        await yard.say(GOAL)
        await _until(yard.waiting)
        (question,) = await yard.waiting()
        assert question["question"].startswith(QUESTION)
        assert (question["thread"], question["agent"]) == ("Console", "coordinator")
        # Nobody corrects the result before the person has spoken.
        assert len(await yard.runs("rates")) == 1
        url = f"/api/agents/{question['agent_id']}/answer"
        answer = await yard.api.post(url, json={"answer": SENT_BACK})
        assert answer.status_code == 204
        await _until(yard.at_rest)

    threads = await yard.threads()
    assert {short: one["state"] for short, one in threads.items()} == {
        "console": "open",
        "rates": "closed",
        "report": "closed",
    }
    assert {one["opened_by"] for one in threads.values()} == {"server", "coordinator"}
    rates = await yard.runs("rates")
    assert [(one["entered_by"], one["answer"]) for one in rates] == [
        ("coordinator", WRONG),
        ("coordinator", RIGHT),
    ]
    assert [one["answer"] for one in await yard.runs("report")] == [REPORT]
    first, *later = await yard.runs("console")
    assert (first["entered_by"], first["notices"]) == ("person", [])
    assert {one["entered_by"] for one in later} == {"server"}
    # Each result was told once, alone or together with another one.
    told = [notice["text"] for one in later for notice in one["notices"]]
    assert sorted(told) == sorted([WRONG, RIGHT, REPORT])
    assert {one["state"] for one in (first, *later)} == {"finished"}


class Restless:
    """A coordinator that begins new work after each result, until it is told."""

    def __init__(self) -> None:
        self.told_to_stop = False

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        asked = _asked(messages)
        if not _coordinates(info):
            return ModelResponse([TextPart("Done.")])
        self.told_to_stop |= asked.endswith("Stop it.")
        if asked.endswith(GOAL):
            given = {"title": "Rates", "task": "Write the rates."}
            return _next(messages, [[ToolCallPart("open_thread", given)]], "Begun.")
        if self.told_to_stop:
            return ModelResponse([TextPart("I leave it.")])
        again = {"thread": "rates", "task": "Look once more."}
        return _next(messages, [[ToolCallPart("add_task", again)]], "Once more.")


async def test_a_restless_console_is_held_until_a_person_writes(
    yard: Yard, run_worker: RunWorker, tmp_path: Path
) -> None:
    async def held() -> bool:
        console = (await yard.threads())["console"]
        # The last task of the thread still ends, and its notice waits.
        line = await yard.runs("console")
        return console["held_for"] == "notices" and line[-1]["state"] == "waiting"

    async with run_worker(Restless(), tmp_path):
        await yard.say(GOAL)
        await _until(held)
        states = [one["state"] for one in await yard.runs("console")]
        assert states == ["finished"] * 11 + ["waiting"]
        assert len(await yard.runs("rates")) == 11
        await yard.say("Stop it.")
        await _until(yard.at_rest)

    assert (await yard.threads())["console"]["held_by"] is None
    console = await yard.runs("console")
    assert [one["entered_by"] for one in console[-3:]] == ["server", "person", "server"]
    assert [one["answer"] for one in console[-2:]] == ["I leave it."] * 2
    assert len(await yard.runs("rates")) == 11


class Writer:
    """A coordinator that writes a file itself and changes it in its next run."""

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        plan = {"name": "plan.md"}
        if _asked(messages).endswith("Write a plan."):
            text = {"text": "1. Rates\n2. Report\n"}
            return _next(messages, [[ToolCallPart("save_text", plan | text)]], "Done.")
        # The first call names a passage that is not there.
        changes = [
            [
                ToolCallPart(
                    "change_project_file", plan | {"passage": one, "new": "Fees"}
                )
            ]
            for one in ("Rate card", "Rates")
        ]
        return _next(messages, changes, "Changed.")


async def test_the_coordinator_writes_a_file_and_changes_it(
    yard: Yard, run_worker: RunWorker, tmp_path: Path
) -> None:
    async with run_worker(Writer(), tmp_path):
        for text in ("Write a plan.", "Call them fees."):
            await yard.say(text)
            await _until(yard.at_rest)
    url = f"/api/projects/{yard.id}/files/plan.md"
    versions = (await yard.api.get(url)).json()
    runs = await yard.runs("console")
    assert [one["answer"] for one in runs] == ["Done.", "Changed."]
    assert [(one["version"], one["run_id"]) for one in versions] == [
        (2, runs[1]["id"]),
        (1, runs[0]["id"]),
    ]
    assert all(one["by_coordinator"] for one in versions)
    # Each run of the console says what it saved.
    assert [[one["version"] for one in run["files"]] for run in runs] == [[1], [2]]
    assert (await yard.api.get(f"{url}/content")).text == "1. Fees\n2. Report\n"
    first = await yard.api.get(f"{url}/content", params={"version": 1})
    assert first.text == "1. Rates\n2. Report\n"


class Rewriter:
    """A coordinator that writes its file anew in its next run."""

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        plan = {"name": "plan.md"}
        if _asked(messages).endswith("Write a plan."):
            first = ToolCallPart("save_text", plan | {"text": "one"})
            return _next(messages, [[first]], "Done.")
        anew = ToolCallPart("save_text", plan | {"text": "two"})
        look = ToolCallPart("read_project_file", plan)
        return _next(messages, [[anew], [look], [anew]], "Anew.")


async def test_the_coordinator_looks_at_its_file_before_it_writes_it_anew(
    yard: Yard, run_worker: RunWorker, tmp_path: Path
) -> None:
    async with run_worker(Rewriter(), tmp_path):
        for text in ("Write a plan.", "Write it anew."):
            await yard.say(text)
            await _until(yard.at_rest)
    second = (await yard.runs("console"))[1]
    assert [one["version"] for one in second["files"]] == [2]
    events = (await yard.api.get(f"/api/runs/{second['id']}/events")).json()
    told = [one["data"] for one in events if one["kind"] == "tool_returned"]
    assert [one["succeeded"] for one in told] == [False, True, True]
    said = "The project has version 1 of it, from the coordinator, and you have not"
    assert said in told[0]["result"]["text"]

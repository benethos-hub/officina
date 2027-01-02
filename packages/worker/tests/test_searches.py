"""A run searches the web with the example of the repository.

The server and the worker are real. Stand-ins take the place of the models, of
the provider that searches and of the page. Nothing here contacts the network.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelConnectionError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    NativeToolCallPart,
    NativeToolReturnPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.native_tools import WebSearchTool
from pydantic_ai.profiles import ModelProfile

from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.web.pages import Page

pytestmark = pytest.mark.example_config

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]

PAGE = "https://pages.example/one"
FIND = "Find the newest release."
READ = "Read the page on it."
BOTH = "Find the newest release and read the page on it."


@pytest.fixture
def searcher() -> FunctionModel:
    """Stands in for the model whose provider searches. At first it is away."""
    away = [ModelConnectionError("small", "The connection was cut.")]

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if away:
            raise away.pop()
        call = {"query": "newest release"}
        results = [{"title": "Page one", "url": PAGE}]
        return ModelResponse(
            [
                NativeToolCallPart("web_search", call, tool_call_id="1"),
                NativeToolReturnPart("web_search", results, tool_call_id="1"),
                TextPart("The newest is 3."),
            ]
        )

    profile = ModelProfile(supported_native_tools=frozenset({WebSearchTool}))
    return FunctionModel(answer, profile=profile)


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The addresses of the pages that a worker fetched."""
    asked = []

    async def fetch(address: str) -> Page:
        asked.append(address)
        return Page(address, ["Release 3 is out."])

    monkeypatch.setattr("benethos_officina_worker.turns.web.fetch", fetch)
    return asked


def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Stand in for the model of the dispatcher and of those that search."""
    [task] = [
        str(part.content)
        for part in messages[0].parts
        if isinstance(part, UserPromptPart)
    ]
    results = [
        part.model_response_str()
        for one in messages
        for part in one.parts
        if isinstance(part, ToolReturnPart)
    ]
    if task.endswith(BOTH):
        # One agent searches, and another one reads what it found.
        if len(results) < 2:
            call = {"type": "web-researcher", "task": (FIND, READ)[len(results)]}
            return ModelResponse([ToolCallPart("spawn_agent", call)])
    elif not results:
        assert {"search_web", "read_page"} <= {one.name for one in info.function_tools}
        if task.endswith(FIND):
            call = {"question": "Which release is the newest?"}
            return ModelResponse([ToolCallPart("search_web", call)])
        return ModelResponse([ToolCallPart("read_page", {"address": PAGE})])
    return ModelResponse([TextPart(results[-1])])


async def test_agents_of_a_run_read_what_one_of_them_found(
    run_worker: RunWorker,
    open_line: OpenLine,
    searcher: FunctionModel,
    fetched: list[str],
    tmp_path: Path,
) -> None:
    line = await open_line(name="releases")
    asked_for: list[Marks] = []
    async with run_worker(_answer, tmp_path, searcher=searcher, asked_for=asked_for):
        await line.enter(BOTH)
        assert await line.ended() == ["finished"]
        events = await line.events()
        # A page that an earlier run found is not read in a later one.
        await line.enter(READ, "web-researcher")
        assert await line.ended() == ["finished", "finished"]
        later = await line.events()
    [search] = [one for one in events if one["kind"] == "web_searched"]
    assert search["data"]["question"]["text"] == "Which release is the newest?"
    assert search["data"]["queries"] == ["newest release"]
    assert search["data"]["pages"] == [{"title": "Page one", "address": PAGE}]
    answer = events[-1]["data"]["result"]["text"]
    assert "come from outside" in answer
    assert "Release 3 is out." in answer
    assert "No search of this run" in later[-1]["data"]["result"]["text"]
    assert fetched == [PAGE]
    # Each request is made for the agent that needs it, in its run and project.
    runs = {one["id"] for one in await line.runs()}
    agents = {one["agent_id"] for one in events + later}
    assert {str(one.run) for one in asked_for} == runs
    assert {str(one.agent) for one in asked_for} == agents
    assert {str(one.project) for one in asked_for} == {
        one["project_id"] for one in await line.runs()
    }


async def test_a_worker_without_a_model_for_it_does_not_search(
    run_worker: RunWorker, open_line: OpenLine, fetched: list[str], tmp_path: Path
) -> None:
    line = await open_line(name="releases")
    async with run_worker(_answer, tmp_path):
        await line.enter(FIND, "web-researcher")
        assert await line.ended() == ["finished"]
        events = await line.events()
    assert "does not search the web" in events[-1]["data"]["result"]["text"]
    assert not [one for one in events if one["kind"] == "web_searched"]
    assert fetched == []

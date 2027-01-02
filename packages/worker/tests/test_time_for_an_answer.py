"""How long an agent waits for the judge of a command and for a search of the web.

The clock of these tests moves by itself. Whoever sleeps goes on at once, and the clock
shows the time at which that would have been.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.native_tools import WebSearchTool
from pydantic_ai.profiles import ModelProfile

from benethos_officina_worker.web.search import SearchError, search

SEARCHES = ModelProfile(supported_native_tools=frozenset({WebSearchTool}))


@pytest.fixture
async def clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[], float]:
    """Move the clock of the loop instead of waiting. Return what reads the clock."""
    loop: Any = asyncio.get_running_loop()
    selector, now = loop._selector, 0.0
    select = selector.select

    def moved(timeout: float | None = None) -> Any:
        nonlocal now
        if timeout:
            now += timeout
        # Without a time to wait for, something from outside of the loop is due.
        return select(None if timeout is None else 0)

    monkeypatch.setattr(loop, "time", lambda: now)
    monkeypatch.setattr(selector, "select", moved)
    return lambda: now


async def test_a_search_has_its_time_as_a_whole(clock: Callable[[], float]) -> None:
    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(1000)
        raise AssertionError("Nobody waits so long.")

    with pytest.raises(SearchError, match="TimeoutError"):
        await search(FunctionModel(answer, profile=SEARCHES), "Which one?")
    assert clock() == pytest.approx(90)

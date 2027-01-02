"""How long an agent waits for the judge of a command and for a search of the web.

The clock of these tests moves by itself. Whoever sleeps goes on at once, and the clock
shows the time at which that would have been.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelHTTPError, ModelOverloadedError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    NativeToolReturnPart,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.native_tools import WebSearchTool
from pydantic_ai.profiles import ModelProfile

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_worker.commands.check import CommandCheck, Verdict
from benethos_officina_worker.commands.scripts import Scripts
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.turns.repeating import BRIEFLY, Repeated
from benethos_officina_worker.web.search import SearchError, search
from given_messages import given

SEARCHES = ModelProfile(supported_native_tools=frozenset({WebSearchTool}))
PAGE = "https://pages.example/one"
CHECK = Check(
    name="careful",
    description="For work in a repository.",
    allow=(),
    refuse=(),
    judge="small",
    person=True,
    instructions="Refuse what leaves the working copy.",
)
KIND = given(
    AgentType,
    name="engineer",
    description="Changes files.",
    model="default",
    tools=("run_command",),
    spawns=(),
    workplace="own",
    checks="careful",
    instructions="Be careful.",
)


class Away:
    """Stands in for the judge and for the model that searches.

    Its provider is away for so many tries, and each try takes so many seconds.
    """

    def __init__(self, tries: int, takes: float = 0) -> None:
        self._left = tries
        self._takes = takes
        self.asked = 0

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        self.asked += 1
        await asyncio.sleep(self._takes)
        if self._left:
            self._left -= 1
            raise ModelHTTPError.for_category(
                ModelOverloadedError, status_code=529, model_name="small"
            )
        if info.output_tools:
            verdict = {"reason": "Harmless.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        pages = [{"title": "Page one", "url": PAGE}]
        found = NativeToolReturnPart("web_search", pages, tool_call_id="1")
        return ModelResponse([found, TextPart("The newest is 3.")])

    def model(self) -> Model:
        """Return it as the worker asks it."""
        asked = FunctionModel(self, profile=SEARCHES)
        return Repeated(asked, 600, at_most=BRIEFLY)


async def _verdict(away: Away) -> Verdict:
    check = CommandCheck(CHECK, KIND, "Add a function.", lambda _: away.model())
    return await check.verdict_on("make", Scripts(Parts(Path())))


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


async def test_the_judge_and_the_search_outlast_a_short_outage(
    clock: Callable[[], float],
) -> None:
    judge, searcher = Away(tries=2), Away(tries=2)
    assert (await _verdict(judge)).decision == "allow"
    assert (judge.asked, clock()) == (3, pytest.approx(6))
    assert (await search(searcher.model(), "Which one?")).text == "The newest is 3."
    assert (searcher.asked, clock()) == (3, pytest.approx(12))


@pytest.mark.parametrize(
    ("takes", "asked", "ends", "error"),
    [
        # After 2, 6, 14 and 30 seconds it is asked again, and then no more.
        (0, 5, 30, "ModelOverloadedError"),
        # The repeats begin after the first error, and each try takes of their time.
        (5, 5, 40, "ModelOverloadedError"),
        # The time of the judge ends in the third try.
        (25, 3, 60, "TimeoutError"),
        # Its first try takes all of it.
        (100, 1, 60, "TimeoutError"),
    ],
)
async def test_the_time_of_the_judge_holds_all_its_tries(
    takes: float, asked: int, ends: float, error: str, clock: Callable[[], float]
) -> None:
    judge = Away(tries=100, takes=takes)
    verdict = await _verdict(judge)
    assert verdict.decision == "unsure"
    assert verdict.reason == f"The judge gave no verdict ({error})."
    assert (judge.asked, clock()) == (asked, pytest.approx(ends))


async def test_the_time_of_a_search_holds_all_its_tries(
    clock: Callable[[], float],
) -> None:
    searcher = Away(tries=100, takes=50)
    with pytest.raises(SearchError, match="TimeoutError"):
        await search(searcher.model(), "Which one?")
    assert (searcher.asked, clock()) == (2, pytest.approx(90))

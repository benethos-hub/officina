"""Agents are stopped by a person, or because the agent above them ended."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.turns import (
    AddStep,
    NothingToDo,
    Step,
    StepStored,
)
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    RunState,
    StoredRuns,
    UnknownRunError,
)
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.turns.events import TurnOverError
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given

STOPPED = AgentState.STOPPED

BeginRun = Callable[..., Awaitable[UUID]]


async def _grow(family: Any) -> tuple[UUID, UUID, UUID]:
    """Give the root a child that works, one that asks, and a grandchild."""
    await family.spawn("a", "reader")
    await family.spawn("b")
    works, asks = await family.children()
    await family.begin(works)
    await family.spawn("c", by=works)
    grandchild = (await family.children())[-1]
    await family.begin(asks)
    await family.ask(asks)
    await family.wait("ask", agent_id=asks)
    return works, asks, grandchild


async def test_a_stopped_run_gets_no_turn_and_no_step(
    family: Any,
    runs: Runs,
    turns: Turns,
    stored_runs: StoredRuns,
) -> None:
    works, asks, grandchild = await _grow(family)
    step = given(Step, number=1, message=b"[]")
    add = given(AddStep, agent_id=works, turn=1, step=step, takes=())
    assert await turns.add_step(add) == given(StepStored, messages=())

    await runs.stop(family.run_id)
    assert (await stored_runs.run(family.run_id)).state == RunState.STOPPED
    agents = await family.agents()
    assert [agent.state for agent in agents] == [STOPPED] * 4
    assert [agent.question for agent in agents] == [None] * 4
    second = given(
        AddStep,
        agent_id=works,
        turn=1,
        step=given(Step, number=2, message=b"[]"),
        takes=(),
    )
    assert await turns.add_step(second) == TurnOver()
    assert await family.spawn("d", by=works) == TurnOver()
    with pytest.raises(TurnOverError):
        await family.finish(works)
    for agent_id in (family.root, works, asks, grandchild):
        assert await family.begin(agent_id) == NothingToDo()


async def test_only_a_worker_that_has_an_agent_is_told_of_its_stop(
    family: Any, runs: Runs, told_stopped: list[UUID]
) -> None:
    works, _, grandchild = await _grow(family)
    await family.wait("ask", "b")
    await family.begin(grandchild)
    await runs.stop(family.run_id)
    # The others wait. No worker has them.
    assert sorted(told_stopped) == sorted([works, grandchild])
    await runs.stop(family.run_id)
    assert len(told_stopped) == 2


async def test_a_worker_is_told_when_an_agent_above_has_ended(
    family: Any, told_stopped: list[UUID]
) -> None:
    works, _, grandchild = await _grow(family)
    await family.begin(grandchild)
    await family.finish(works)
    assert told_stopped == [grandchild]


async def test_a_run_that_has_ended_stays_as_it_is(
    family: Any, runs: Runs, stored_runs: StoredRuns
) -> None:
    await family.finish(family.root)
    await runs.stop(family.run_id)
    assert (await stored_runs.run(family.run_id)).state == RunState.FINISHED
    assert await family.state() == AgentState.FINISHED


async def test_a_run_that_no_worker_has_begun_is_stopped(
    runs: Runs, stored_runs: StoredRuns, begin_run: BeginRun
) -> None:
    run_id = await begin_run("a task")
    await runs.stop(run_id)
    assert (await stored_runs.run(run_id)).state == RunState.STOPPED
    # Stopping again changes nothing.
    await runs.stop(run_id)
    with pytest.raises(UnknownRunError):
        await runs.stop(uuid4())


@pytest.mark.parametrize("end", ["finish", "fail", "lose"])
async def test_an_agent_that_ends_leaves_none_below_it_behind(
    end: str, family: Any
) -> None:
    """The child in the middle ends. The root and its other child go on."""
    works, asks, grandchild = await _grow(family)
    await family.begin(grandchild)
    await family.spawn("e", "reader", by=works)
    waiting = (await family.children())[-1]
    if end == "lose":
        for _ in range(3):
            await family.begin(works)
    else:
        await getattr(family, end)(works)
    states = {agent.id: agent.state for agent in await family.agents()}
    ended = AgentState.FINISHED if end == "finish" else AgentState.FAILED
    assert states == {
        family.root: AgentState.WORKING,
        works: ended,
        asks: AgentState.WAITING,
        grandchild: STOPPED,
        waiting: STOPPED,
    }
    # One of them had a task that no worker saw yet.
    assert await family.new_tasks() == set()
    assert await family.begin(grandchild) == NothingToDo()


async def test_all_levels_below_an_agent_are_stopped(family: Any) -> None:
    works, asks, grandchild = await _grow(family)
    await family.fail(family.root)
    for agent_id in (works, asks, grandchild):
        assert await family.state(agent_id) == STOPPED
    # The console of the project hears of the end. No agent of the run gets a task.
    tasks = await family.new_tasks()
    assert tasks.isdisjoint({family.root, works, asks, grandchild})


async def test_no_task_is_stored_for_an_agent_that_is_at_an_end(
    family: Any, runs: Runs
) -> None:
    """Its child ends at the same moment, and the result comes too late."""
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    await runs.stop(family.run_id)
    with pytest.raises(TurnOverError):
        await family.finish(child)
    # The console of the project hears of the end. No agent of the run gets a task.
    assert (await family.new_tasks()).isdisjoint({family.root, child})
    assert await family.state() == STOPPED

"""An event of the newest turn is stored once and changes its agent."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from benethos_officina_common.messaging.events import Event
from benethos_officina_common.messaging.turns import BeginTurn, Task
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    RunState,
    StoredRuns,
)
from benethos_officina_server.domain.turns.events import (
    EventRefusedError,
    Events,
    SeqTakenError,
    TurnOverError,
    UnknownAgentError,
)
from benethos_officina_server.domain.turns.turns import Turns

MakeEvent = Callable[..., Event]
Start = Callable[..., Awaitable[Task]]
Working = Callable[..., Awaitable[UUID]]


async def test_an_event_is_read_back_as_it_was(
    working: Working, events: Events, stored_runs: StoredRuns, make_event: MakeEvent
) -> None:
    run_id = await working()
    event = make_event(run_id, 1, "agent_finished")
    await events.take(event)
    (stored,) = await stored_runs.events(run_id, after=0, limit=10)
    assert stored.event == event
    assert stored.position > 0


@pytest.mark.parametrize("time", [datetime.min, datetime.max], ids=["first", "last"])
async def test_the_first_and_the_last_time_are_stored(
    time: datetime,
    working: Working,
    events: Events,
    stored_runs: StoredRuns,
    make_event: MakeEvent,
) -> None:
    run_id = await working()
    event = make_event(run_id, 1).model_copy(update={"time": time.replace(tzinfo=UTC)})
    await events.take(event)
    (stored,) = await stored_runs.events(run_id, after=0, limit=1)
    assert stored.event == event


async def test_the_same_event_is_stored_once(
    working: Working, events: Events, stored_runs: StoredRuns, make_event: MakeEvent
) -> None:
    run_id = await working()
    last = make_event(run_id, 1, "agent_finished")
    await events.take(last)
    # The turn is over by now. The event is known all the same.
    await events.take(last)
    assert len(await stored_runs.events(run_id, after=0, limit=10)) == 1


async def test_a_number_is_taken_once(
    working: Working, events: Events, stored_runs: StoredRuns, make_event: MakeEvent
) -> None:
    run_id = await working()
    await events.take(make_event(run_id, 1))
    with pytest.raises(SeqTakenError):
        await events.take(make_event(run_id, 1, "agent_failed"))
    assert len(await stored_runs.events(run_id, after=0, limit=10)) == 1
    (agent,) = await stored_runs.agents(run_id)
    assert agent.state == AgentState.WORKING


async def test_the_database_lets_an_agent_end_once(
    working: Working, database: Database, make_event: MakeEvent
) -> None:
    run_id = await working()
    async with database.transaction() as data:
        await data.events.add(make_event(run_id, 1, "agent_finished"))
    with pytest.raises(IntegrityError, match="events_end_key"):
        async with database.transaction() as data:
            await data.events.add(make_event(run_id, 2, "agent_failed"))


async def test_the_database_takes_no_event_with_the_run_of_another_agent(
    working: Working, database: Database, make_event: MakeEvent
) -> None:
    run_id, other = await working(), await working()
    event = make_event(run_id, 1).model_copy(update={"run_id": other})
    with pytest.raises(IntegrityError, match="events_run_id_agent_id_fkey"):
        async with database.transaction() as data:
            await data.events.add(event)


async def test_an_event_of_an_unknown_agent_is_refused(
    working: Working, events: Events, make_event: MakeEvent
) -> None:
    run_id, other = await working(), await working()
    of_agent = make_event(run_id, 1)
    for wrong in (
        {"run_id": uuid4()},
        {"agent_id": uuid4()},
        # The agent is there, in another run.
        {"run_id": other},
    ):
        with pytest.raises(UnknownAgentError):
            await events.take(of_agent.model_copy(update=wrong))


async def test_an_event_of_a_turn_that_is_over_is_refused(
    start: Start,
    turns: Turns,
    events: Events,
    stored_runs: StoredRuns,
    make_event: MakeEvent,
) -> None:
    task = await start()
    with pytest.raises(TurnOverError):
        await events.take(make_event(task.run_id, 1))  # No turn began.
    for _ in range(2):
        await turns.begin(BeginTurn(id=uuid4(), task=task))
    with pytest.raises(TurnOverError):
        await events.take(make_event(task.run_id, 1, turn=1))
    await events.take(make_event(task.run_id, 1, "agent_finished", turn=2))
    with pytest.raises(TurnOverError):
        await events.take(make_event(task.run_id, 2, turn=2))
    assert issubclass(TurnOverError, EventRefusedError)
    assert len(await stored_runs.events(task.run_id, after=0, limit=10)) == 1


@pytest.mark.parametrize("end", ["finished", "failed"])
async def test_the_agent_and_its_run_follow_the_events(
    end: str,
    working: Working,
    events: Events,
    stored_runs: StoredRuns,
    make_event: MakeEvent,
) -> None:
    run_id, other = await working(), await working()
    assert (await stored_runs.run(run_id)).state == RunState.RUNNING
    await events.take(make_event(run_id, 1, "agent_started"))
    await events.take(make_event(run_id, 2, f"agent_{end}"))
    assert (await stored_runs.run(run_id)).state == end
    (agent,) = await stored_runs.agents(run_id)
    assert (agent.state, agent.turn_open) == (end, False)
    assert (await stored_runs.run(other)).state == RunState.RUNNING


async def test_events_are_read_after_a_position_and_up_to_a_limit(
    working: Working, events: Events, stored_runs: StoredRuns, make_event: MakeEvent
) -> None:
    run_id, other = await working(), await working()
    for seq in range(1, 6):
        await events.take(make_event(run_id, seq))
        await events.take(make_event(other, seq))
    every = await stored_runs.events(run_id, after=0, limit=10)
    positions = [stored.position for stored in every]
    assert positions == sorted(positions)
    assert [stored.event.seq for stored in every] == [1, 2, 3, 4, 5]
    assert await stored_runs.events(run_id, after=positions[1], limit=2) == every[2:4]
    assert await stored_runs.events(run_id, after=positions[-1], limit=2) == []

"""Runs and events are stored once and read back in their order."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from agent_xt_common.events import Event
from agent_xt_server.runs import RunState, SeqTakenError, UnknownRunError
from agent_xt_server.storage.database import Database


async def test_an_opened_run_is_read_back(database: Database) -> None:
    run_id = await database.open_run("Read a file.")
    run = await database.run(run_id)
    assert (run.id, run.task, run.state) == (run_id, "Read a file.", RunState.OPENED)
    assert run.opened_at.tzinfo is not None


async def test_the_newest_run_comes_first(database: Database) -> None:
    opened = [await database.open_run(f"task {number}") for number in range(3)]
    assert [run.id for run in await database.runs()] == opened[::-1]


async def test_an_unknown_run_is_an_error(
    database: Database, make_event: Callable[..., Event]
) -> None:
    with pytest.raises(UnknownRunError):
        await database.run(uuid4())
    with pytest.raises(UnknownRunError):
        await database.add_event(make_event(uuid4(), 1))


async def test_an_event_is_read_back_as_it_was(
    database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    event = make_event(run_id, 1, "agent_finished")
    position = await database.add_event(event)
    (stored,) = await database.events(run_id, after=0, limit=10)
    assert (stored.position, stored.event) == (position, event)


@pytest.mark.parametrize("time", [datetime.min, datetime.max], ids=["first", "last"])
async def test_the_first_and_the_last_time_are_stored(
    time: datetime, database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    event = make_event(run_id, 1).model_copy(update={"time": time.replace(tzinfo=UTC)})
    await database.add_event(event)
    (stored,) = await database.events(run_id, after=0, limit=1)
    assert stored.event == event


async def test_the_same_event_is_stored_once(
    database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    event = make_event(run_id, 1)
    assert await database.add_event(event) is not None
    assert await database.add_event(event) is None
    assert len(await database.events(run_id, after=0, limit=10)) == 1


async def test_a_number_is_taken_once(
    database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    await database.add_event(make_event(run_id, 1))
    with pytest.raises(SeqTakenError):
        await database.add_event(make_event(run_id, 1, "agent_failed"))
    assert len(await database.events(run_id, after=0, limit=10)) == 1
    assert (await database.run(run_id)).state == RunState.OPENED


@pytest.mark.parametrize("end", ["finished", "failed"])
async def test_the_state_of_the_run_follows_its_events(
    end: str, database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    other = await database.open_run("another task")
    states = []
    for seq, kind in enumerate(["agent_started", "model_requested", f"agent_{end}"], 1):
        await database.add_event(make_event(run_id, seq, kind))
        states.append((await database.run(run_id)).state)
    assert states == ["running", "running", end]
    assert (await database.run(other)).state == RunState.OPENED


async def test_events_are_read_after_a_position_and_up_to_a_limit(
    database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    other = await database.open_run("another task")
    positions = []
    for seq in range(1, 6):
        positions.append(await database.add_event(make_event(run_id, seq)))
        await database.add_event(make_event(other, seq))
    assert positions == sorted(positions, key=lambda position: position or 0)

    read = await database.events(run_id, after=positions[1] or 0, limit=2)
    assert [stored.position for stored in read] == positions[2:4]
    assert [stored.event.seq for stored in read] == [3, 4]
    assert await database.events(run_id, after=positions[-1] or 0, limit=2) == []

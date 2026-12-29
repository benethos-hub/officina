"""A run starts with its agent and a task, and is read back."""

from __future__ import annotations

from uuid import uuid4

import pytest

from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.runs.reading import AgentState, StoredRuns, UnknownRunError
from agent_xt_server.domain.runs.runs import Runs
from agent_xt_server.shared.records import NewAgent, RunState


async def test_a_started_run_has_one_agent_that_is_ready(
    runs: Runs, stored_runs: StoredRuns, catalog: Catalog
) -> None:
    run_id = await runs.start("Read a file.")
    run = await stored_runs.run(run_id)
    assert (run.id, run.task, run.state) == (run_id, "Read a file.", RunState.OPENED)
    assert run.opened_at.tzinfo is not None
    (agent,) = await stored_runs.agents(run_id)
    assert (agent.run_id, agent.parent_id) == (run_id, None)
    assert agent.type == catalog.root
    assert (agent.task, agent.state) == ("Read a file.", AgentState.READY)
    assert (agent.turn, agent.turn_open, agent.lost_turns) == (0, False, 0)


async def test_the_newest_run_comes_first(runs: Runs, stored_runs: StoredRuns) -> None:
    started = [await runs.start(f"task {number}") for number in range(3)]
    assert [run.id for run in await stored_runs.runs()] == started[::-1]


async def test_the_agents_of_a_run_come_in_the_order_they_were_stored(
    runs: Runs, stored_runs: StoredRuns, database: Database
) -> None:
    run_id = await runs.start("a task")
    await runs.start("another task")
    (root,) = await stored_runs.agents(run_id)
    children = [
        NewAgent(
            uuid4(), run_id, root.id, root.type, None, None, None, f"part {number}"
        )
        for number in range(3)
    ]
    async with database.transaction() as data:
        for child in children:
            await data.agents.add(child, AgentState.READY)
    agents = await stored_runs.agents(run_id)
    assert [agent.id for agent in agents] == [root.id, *(one.id for one in children)]
    assert {agent.parent_id for agent in agents[1:]} == {root.id}


async def test_an_unknown_run_is_an_error(stored_runs: StoredRuns) -> None:
    with pytest.raises(UnknownRunError):
        await stored_runs.run(uuid4())
    assert await stored_runs.agents(uuid4()) == []

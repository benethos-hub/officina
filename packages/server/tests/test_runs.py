"""A run starts with its agent and a task, and is read back."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError

from benethos_officina_common.states import RunState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    StoredRuns,
    UnknownRunError,
)
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.shared.runs import NewAgent

BeginRun = Callable[..., Awaitable[UUID]]


async def test_a_started_run_has_one_agent_that_is_ready(
    begin_run: BeginRun, stored_runs: StoredRuns, catalog: Catalog
) -> None:
    run_id = await begin_run("Read a file.")
    run = await stored_runs.run(run_id)
    assert (run.id, run.task, run.state) == (run_id, "Read a file.", RunState.OPENED)
    assert run.opened_at.tzinfo is not None
    (agent,) = await stored_runs.agents(run_id)
    assert (agent.run_id, agent.parent_id) == (run_id, None)
    assert agent.type == catalog.root
    assert (agent.task, agent.state) == ("Read a file.", AgentState.READY)
    assert (agent.turn, agent.lost_turns) == (0, 0)


async def test_the_database_keeps_one_first_agent_of_a_run(
    begin_run: BeginRun, stored_runs: StoredRuns, database: Database
) -> None:
    run_id = await begin_run("a task")
    (root,) = await stored_runs.agents(run_id)
    other = NewAgent(uuid4(), run_id, None, root.type, None, None, None, "a task")
    with pytest.raises(IntegrityError, match="agents_root_key"):
        async with database.transaction() as data:
            await data.agents.add(other, AgentState.READY)


async def test_the_newest_run_comes_first(
    begin_run: BeginRun, stored_runs: StoredRuns
) -> None:
    started = [await begin_run(f"task {number}") for number in range(3)]
    assert [run.id for run in await stored_runs.runs()] == started[::-1]


async def test_the_agents_of_a_run_come_in_the_order_they_were_stored(
    begin_run: BeginRun, stored_runs: StoredRuns, database: Database
) -> None:
    run_id = await begin_run("a task")
    await begin_run("another task")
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


async def test_the_list_of_runs_can_be_narrowed(
    api: AsyncClient,
    projects: Projects,
    threads: Threads,
    chats: Chats,
    runs: Runs,
    begin_run: BeginRun,
    signed_in: Any,
) -> None:
    async def listed(**query: Any) -> list[str]:
        answer = await api.get("/api/runs", params=query)
        return [one["task"] for one in answer.json()]

    ids = []
    for name in ("one", "two"):
        project = await projects.enter(name)
        thread = await threads.open(project.id, "Count", None)
        for task in ("first", "second"):
            await threads.enter(thread.id, f"{task} of {name}")
        ids.append(str(project.id))
    # No console hears of a chat.
    await chats.begin("ended")
    newest = UUID((await api.get("/api/runs")).json()[0]["id"])
    await runs.stop(newest, by=signed_in.user_id)
    await begin_run("alone")
    assert await listed(project=ids[0]) == ["second of one", "first of one"]
    # The second run of each thread waits in the line.
    assert await listed(at_work=True) == ["alone", "first of two", "first of one"]
    assert await listed(project=ids[1], at_work=True) == ["first of two"]
    assert len(await listed()) == 6
    assert (await api.get("/api/runs", params={"project": "one"})).status_code == 422


async def test_the_list_of_runs_comes_in_pages(
    api: AsyncClient,
    projects: Projects,
    threads: Threads,
    begin_run: BeginRun,
    tables: str,
) -> None:
    async def listed(**query: Any) -> list[str]:
        answer = await api.get("/api/runs", params=query)
        assert answer.status_code == 200, answer.text
        return [one["id"] for one in answer.json()]

    project = await projects.enter("one")
    thread = await threads.open(project.id, "Count", None)
    for number in range(3):
        await threads.enter(thread.id, f"task {number}")
    await begin_run("of another project")
    here = {"project": str(project.id)}
    whole = await listed(**here)
    first = await listed(**here, most=2)
    assert first + await listed(**here, most=2, after=first[-1]) == whole
    assert (len(whole), await listed(**here, after=whole[-1])) == (3, [])
    # Two runs that were entered at the same moment have an order too.
    with psycopg.connect(tables) as connection:
        connection.execute("UPDATE runs SET opened_at = now()")
    pages: list[str] = []
    while page := await listed(most=1, **({"after": pages[-1]} if pages else {})):
        pages += page
    assert pages == await listed()
    assert len(set(pages)) == 4
    unknown = await api.get("/api/runs", params={"after": str(uuid4())})
    assert unknown.status_code == 404
    for most in (0, 201):
        answer = await api.get("/api/runs", params={"most": most})
        assert answer.status_code == 422


async def test_every_run_at_work_is_in_the_list(
    api: AsyncClient, begin_run: BeginRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("benethos_officina_server.web.runs._RUNS_IN_PAGE", 1)
    for number in range(3):
        await begin_run(f"task {number}")
    assert len((await api.get("/api/runs")).json()) == 1
    assert len((await api.get("/api/runs", params={"at_work": True})).json()) == 3
    asked = {"at_work": True, "most": 2}
    assert len((await api.get("/api/runs", params=asked)).json()) == 2

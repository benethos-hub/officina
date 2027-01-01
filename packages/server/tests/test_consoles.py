"""A person writes to the console of a project, and its coordinator answers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import CONSOLE_TOOLS
from benethos_officina_common.messaging.turns import BeginTurn, Briefing, Source, Task
from benethos_officina_common.states import RunState, ThreadKind
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.console.folding import FoldRefusedError
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import (
    ConsoleError,
    Threads,
)
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given

OPENED, WAITING, STOPPED = (
    RunState.OPENED,
    RunState.WAITING,
    RunState.STOPPED,
)

Begin = Callable[[UUID], Awaitable[Briefing]]


@pytest.fixture
def begin(turns: Turns, tasks: Tasks, published: list[Task]) -> Begin:
    """Begin the first turn of the first agent of a run."""

    async def begin(run_id: UUID) -> Briefing:
        await tasks.publish()
        (task,) = [one for one in published if one.run_id == run_id]
        briefing = await turns.begin(BeginTurn(id=uuid4(), task=task))
        assert isinstance(briefing, Briefing)
        return briefing

    return begin


async def test_a_text_becomes_a_run_of_the_coordinator(
    console: UUID, threads: Threads, begin: Begin, published: list[Task]
) -> None:
    briefing = await begin(await threads.enter(console, "Count the cars."))
    kind = briefing.type
    assert (kind.name, briefing.task) == ("coordinator", "Count the cars.")
    assert kind.model == "strong"
    # It works alone, has no copy and reads no file.
    assert set(kind.tools) == CONSOLE_TOOLS
    assert (kind.spawns, kind.workplace) == ((), "none")
    assert (kind.network, kind.checks) == (False, None)
    assert published[0].source is None


async def test_a_coordinator_reads_the_papers_that_the_project_names(
    console: UUID,
    threads: Threads,
    projects: Projects,
    begin: Begin,
    published: list[Task],
) -> None:
    project = (await threads.one(console)).project_id
    papers = ("docs", "README.md")
    await projects.change(project, papers=papers, start_branch="main")
    briefing = await begin(await threads.enter(console, "a"))
    # Of the tools for files it has the one that its type names and that reads.
    assert set(briefing.type.tools) == CONSOLE_TOOLS | {"read_file"}
    assert briefing.console is not None
    assert briefing.console.papers == papers
    assert published[0].source == given(
        Source,
        repository=f"yard_{project}",
        branch="main",
        commit=None,
        thread_branch=None,
        remote=None,
        make=True,
        largest_file=10_000_000,
        start_branch="main",
    )


async def test_a_project_names_its_coordinator_and_the_model(
    console: UUID, threads: Threads, projects: Projects, begin: Begin
) -> None:
    project = (await threads.one(console)).project_id
    await projects.change(project, coordinator="helper", coordinator_model="small")
    kind = (await begin(await threads.enter(console, "a"))).type
    assert (kind.name, kind.model) == ("helper", "small")


async def test_the_console_of_a_project_with_lasting_branches_gets_none(
    projects: Projects, threads: Threads, begin: Begin, published: list[Task]
) -> None:
    project = await projects.enter(
        "parking", makes_repository=True, lasting_branches=True, papers=("docs",)
    )
    (console,) = await threads.of_project(project.id)
    await begin(await threads.enter(console.id, "a"))
    assert published[0].source is not None
    assert published[0].source.thread_branch is None


async def test_a_text_lets_a_held_console_go_on(
    console: UUID, threads: Threads, runs: Runs
) -> None:
    first = await threads.enter(console, "a")
    await threads.enter(console, "b")
    await runs.stop(first)
    assert (await threads.one(console)).held
    await threads.enter(console, "c")
    assert not (await threads.one(console)).held
    states = [one.state for one in await threads.runs(console)]
    assert states == [STOPPED, OPENED, WAITING]


async def test_the_console_stays_open_and_takes_no_type(
    console: UUID, threads: Threads, api: AsyncClient
) -> None:
    with pytest.raises(ConsoleError):
        await threads.enter(console, "a", "reader")
    url = f"/api/threads/{console}"
    closed = await api.post(f"{url}/close")
    assert (closed.status_code, closed.json()) == (
        409,
        {"detail": "The console of a project stays open."},
    )
    entered = await api.post(f"{url}/runs", json={"task": "a", "type": "reader"})
    assert entered.status_code == 409
    assert (await api.get(url)).json()["state"] == "open"


async def test_another_thread_does_not_take_the_name_of_the_console(
    console: UUID, threads: Threads
) -> None:
    project = (await threads.one(console)).project_id
    other = await threads.open(project, "Console", None)
    assert (other.short, other.kind) == ("console-2", ThreadKind.WORK)


async def test_a_run_says_whether_its_agent_began_and_only_such_a_one_is_summed_up(
    console: UUID,
    threads: Threads,
    runs: Runs,
    work: Any,
    api: AsyncClient,
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
) -> None:
    await runs.stop(await threads.enter(console, "Hello."))
    (stopped,) = (await api.get(f"/api/threads/{console}/runs")).json()
    assert (stopped["state"], stopped["began"]) == ("stopped", False)
    folding = ConsoleByPerson(database, live, tasks, catalog)
    project_id = (await threads.one(console)).project_id
    with pytest.raises(FoldRefusedError, match="no run that is not summed up"):
        await folding.fold(project_id, None, by=uuid4())
    family = await work(await threads.enter(console, "Again."))
    await family.finish(family.root, "Here.")
    read = (await api.get(f"/api/threads/{console}/runs")).json()
    assert [one["began"] for one in read] == [False, True]


async def test_a_console_is_not_summed_up_in_a_project_archived_meanwhile(
    console: UUID,
    threads: Threads,
    work: Any,
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
) -> None:
    family = await work(await threads.enter(console, "Hello."))
    await family.finish(family.root, "Hello to you.")
    project_id = (await threads.one(console)).project_id
    folding = ConsoleByPerson(database, live, tasks, catalog)
    async with database.transaction() as data:
        await data.projects.lock(project_id)
        await data.projects.archive(project_id)
        asked = asyncio.create_task(folding.fold(project_id, None, by=uuid4()))
        await asyncio.sleep(0.5)
    with pytest.raises(FoldRefusedError, match="The project is archived"):
        await asked
    assert len(await threads.runs(console)) == 1

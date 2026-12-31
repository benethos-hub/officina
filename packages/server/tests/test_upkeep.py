"""The server lets an agent write the directory of a memory that has become long."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.memory import PointKind, TakeInPoint
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import Author, RunPurpose, RunState, ThreadKind
from benethos_officina_server.domain.catalog import DIRECTORY_TYPE, Catalog
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, NewEntry
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.runs.upkeep import write_directory_when_due
from benethos_officina_server.shared.records import Run, Thread

# One line of an entry below has 62 characters with its end, so two of them fit.
SIZE = 130
TEXT = "a" * 40


@pytest.fixture
def writer() -> AgentType:
    """The type of the writer. It names more than such an agent gets."""
    return AgentType(
        name=DIRECTORY_TYPE,
        description="Writes.",
        model="small",
        tools=("search_web", "read_point"),
        spawns=(),
        workplace="own",
        memory="all",
        instructions="Sort.",
    )


@pytest.fixture
def catalog(console_types: Catalog, memory_types: Any, writer: AgentType) -> Catalog:
    names = [one.name for one in memory_types]
    types = [console_types.type(name) for name in names]
    return Catalog([*(one for one in types if one is not None), writer])


class Upkeep:
    """A project whose directory holds two lines."""

    def __init__(self, project: Any, by_person: MemoryByPerson, runs: Runs) -> None:
        self.project = project
        self.by_person = by_person
        self._runs = runs

    async def write(self, *texts: str, **more: Any) -> list[int]:
        """Let a person write entries."""
        return [
            await self.by_person.write(
                self.project.project_id,
                NewEntry(kind=PointKind.CONVENTION, text=one, **more),
            )
            for one in texts
        ]

    async def fill(self) -> list[int]:
        """Write one entry more than fits."""
        return await self.write(TEXT, TEXT, TEXT)

    async def thread(self) -> Thread | None:
        async with self.project.database.transaction() as data:
            threads = await data.threads.of_project(self.project.project_id)
        return next((one for one in threads if one.kind == ThreadKind.UPKEEP), None)

    async def runs(self) -> list[Run]:
        thread = await self.thread()
        if thread is None:
            return []
        async with self.project.database.transaction() as data:
            return list(await data.runs.of_thread(thread.id))

    async def states(self) -> list[RunState]:
        return [one.state for one in await self.runs()]

    async def begin(self) -> Any:
        """Begin the newest run."""
        return await self.project.work((await self.runs())[-1].id)

    async def end(self, *, failed: bool = False) -> None:
        family = await self.begin()
        await (family.fail if failed else family.finish)(family.root)

    async def stop(self) -> None:
        await self._runs.stop((await self.runs())[-1].id)


@pytest.fixture
async def upkeep(
    project: Any, by_person: MemoryByPerson, projects: Projects, runs: Runs
) -> Upkeep:
    await projects.change(project.project_id, directory_size=SIZE)
    return Upkeep(project, by_person, runs)


async def test_a_run_is_entered_once_the_lines_do_not_fit(upkeep: Upkeep) -> None:
    await upkeep.write(TEXT, TEXT)
    assert await upkeep.thread() is None
    await upkeep.write(TEXT)
    (run,) = await upkeep.runs()
    assert (run.state, run.entered_by) == (RunState.OPENED, Author.SERVER)
    assert (run.purpose, run.place) == (RunPurpose.DIRECTORY, 1)


async def test_the_writer_reaches_nothing_and_asks_nobody(upkeep: Upkeep) -> None:
    await upkeep.fill()
    family = await upkeep.begin()
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    kind = briefing.type
    assert (kind.name, kind.model) == (DIRECTORY_TYPE, "small")
    assert (kind.tools, kind.spawns, kind.workplace) == ((), (), "none")
    assert (kind.memory, briefing.skills, briefing.ends) == ("none", (), "directory")
    # The gateway counts what it uses for the project.
    assert briefing.project_id == upkeep.project.project_id
    (agent,) = await family.agents()
    assert agent.workplace is None


async def test_what_comes_while_one_works_enters_one_more(upkeep: Upkeep) -> None:
    first, *_ = await upkeep.fill()
    await upkeep.write(TEXT)
    await upkeep.by_person.change(first, text="b" * 40)
    assert await upkeep.states() == [RunState.OPENED]
    await upkeep.end()
    assert await upkeep.states() == [RunState.FINISHED, RunState.OPENED]
    await upkeep.end()
    # Nothing changed since.
    assert await upkeep.states() == [RunState.FINISHED] * 2


@pytest.mark.parametrize("how", ["failed", "stopped"])
async def test_a_run_that_did_not_get_there_waits_for_the_next_change(
    how: str, upkeep: Upkeep
) -> None:
    await upkeep.fill()
    await (upkeep.stop() if how == "stopped" else upkeep.end(failed=True))
    assert await upkeep.states() == [RunState(how)]
    thread = await upkeep.thread()
    assert thread is not None
    # Its line is not held, and another run of the project enters none.
    assert not thread.held
    run = await upkeep.project.begin(await upkeep.project.thread())
    await run.family.finish(run.root)
    assert len(await upkeep.runs()) == 1
    await upkeep.write(TEXT)
    assert await upkeep.states() == [RunState(how), RunState.OPENED]


async def test_the_entries_of_the_coordinator_count_once_its_run_has_ended(
    upkeep: Upkeep,
) -> None:
    project = upkeep.project
    offers = await project.leave(await project.thread(), *(TEXT,) * 3)
    # An offer is no entry yet.
    assert await upkeep.runs() == []
    coordinator, _ = await project.coordinate()
    for one in offers:
        await coordinator.told(
            TakeInPoint(point=one, text=None, reason="", replaces=None)
        )
    # The end of another run changes nothing about that.
    other = await project.begin(await project.thread("Gates"))
    await other.family.finish(other.root)
    assert await upkeep.runs() == []
    await coordinator.family.finish(coordinator.root)
    assert await upkeep.states() == [RunState.OPENED]


async def test_an_entry_that_goes_counts_and_a_pinned_one_takes_no_room(
    upkeep: Upkeep,
) -> None:
    first, *_ = await upkeep.fill()
    await upkeep.end()
    await upkeep.write(TEXT)
    await upkeep.end()
    await upkeep.by_person.block(first)
    assert (await upkeep.states())[-1] == RunState.OPENED
    await upkeep.end()
    # With one less in the directory the lines fit.
    (rest, *_) = [one.id for one in await upkeep.project.entries() if one.id != first]
    await upkeep.by_person.change(rest, pinned=True)
    assert await upkeep.states() == [RunState.FINISHED] * 3


async def test_a_smaller_size_enters_none_by_itself(
    upkeep: Upkeep, projects: Projects
) -> None:
    await upkeep.write(TEXT)
    await projects.change(upkeep.project.project_id, directory_size=50)
    assert await upkeep.runs() == []
    # What changed before counts when the server looks the next time.
    run = await upkeep.project.begin(await upkeep.project.thread())
    await run.family.finish(run.root)
    assert await upkeep.states() == [RunState.OPENED]


async def test_the_thread_is_shown_nowhere(
    upkeep: Upkeep, threads: Threads, projects: Projects, api: AsyncClient
) -> None:
    project = upkeep.project
    await projects.change(project.project_id, threads_at_work=1)
    await upkeep.fill()
    await upkeep.begin()
    # It takes no place of the threads that work.
    await project.begin(await project.thread())
    url = f"/api/projects/{project.project_id}/threads"
    assert {one["kind"] for one in (await api.get(url)).json()} == {"work", "console"}
    listed = (await api.get("/api/overview/projects")).json()["projects"]
    (counts,) = [one for one in listed if one["id"] == str(project.project_id)]
    assert (counts["runs_working"], counts["threads_working"]) == (1, 1)
    # Its console hears of the thread for work alone.
    run, console = await project.brief()
    assert "Upkeep" not in console.overview
    assert run is not None


async def test_a_person_enters_nothing_there(upkeep: Upkeep, api: AsyncClient) -> None:
    await upkeep.fill()
    await upkeep.end()
    thread = await upkeep.thread()
    assert thread is not None
    url = f"/api/threads/{thread.id}"
    for answer in (
        await api.post(f"{url}/runs", json={"task": "Write."}),
        await api.post(f"{url}/close", json={"take_result": False}),
        await api.post(f"{url}/bring-in"),
    ):
        assert answer.status_code == 409, answer.text
        assert answer.json()["detail"] == "The server keeps this thread for itself."


async def test_nobody_hears_of_the_end_and_nothing_is_offered(
    upkeep: Upkeep, threads: Threads
) -> None:
    await upkeep.fill()
    await upkeep.end()
    console: UUID = upkeep.project.console
    assert await threads.runs(console) == []
    entries = await upkeep.project.entries()
    assert len(entries) == 3


async def test_an_archived_project_gets_none(
    upkeep: Upkeep, projects: Projects, catalog: Catalog
) -> None:
    project_id = upkeep.project.project_id
    await upkeep.write(TEXT)
    # A run is due now, and nothing has asked for it yet.
    await projects.change(project_id, directory_size=50)
    await projects.archive(project_id)
    async with upkeep.project.database.transaction() as data:
        await write_directory_when_due(data, catalog, project_id)
    assert await upkeep.runs() == []


async def test_without_the_type_nobody_writes_one(
    upkeep: Upkeep, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Catalog, "type", lambda self, name: None)
    await upkeep.fill()
    assert await upkeep.states() == []
    assert "there is no type directory-writer" in caplog.text

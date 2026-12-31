"""The server lets an agent write the directory of a memory that has become long."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import TakeInPoint
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import Author, RunPurpose, RunState
from benethos_officina_server.domain.catalog import DIRECTORY_TYPE, Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.upkeep import write_directory_when_due

TEXT = "a" * 40


@pytest.fixture
def catalog(types_with_a_writer: Catalog) -> Catalog:
    return types_with_a_writer


async def test_a_run_is_entered_once_the_lines_do_not_fit(upkeep: Any) -> None:
    await upkeep.write(TEXT, TEXT)
    assert await upkeep.thread() is None
    await upkeep.write(TEXT)
    (run,) = await upkeep.runs()
    assert (run.state, run.entered_by) == (RunState.OPENED, Author.SERVER)
    assert (run.purpose, run.place) == (RunPurpose.DIRECTORY, 1)


async def test_the_writer_reaches_nothing_and_asks_nobody(upkeep: Any) -> None:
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


async def test_what_comes_while_one_works_enters_one_more(upkeep: Any) -> None:
    first, *_ = await upkeep.fill()
    # Its agent is told of what comes before it begins.
    await upkeep.write(TEXT)
    family = await upkeep.begin()
    await family.begin(family.root)
    await upkeep.write(TEXT)
    await upkeep.by_person.change(first, text="b" * 40)
    assert await upkeep.states() == [RunState.RUNNING]
    await family.finish(family.root)
    assert await upkeep.states() == [RunState.FINISHED, RunState.OPENED]
    await upkeep.end()
    # Nothing changed since.
    assert await upkeep.states() == [RunState.FINISHED] * 2


@pytest.mark.parametrize("how", ["failed", "stopped"])
async def test_a_run_that_did_not_get_there_waits_for_the_next_change(
    how: str, upkeep: Any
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
    upkeep: Any,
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
    upkeep: Any,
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
    upkeep: Any, projects: Projects
) -> None:
    await upkeep.write(TEXT)
    await projects.change(upkeep.project.project_id, directory_size=50)
    assert await upkeep.runs() == []
    # What changed before counts when the server looks the next time.
    run = await upkeep.project.begin(await upkeep.project.thread())
    await run.family.finish(run.root)
    assert await upkeep.states() == [RunState.OPENED]


async def test_the_thread_is_shown_nowhere(
    upkeep: Any, threads: Threads, projects: Projects, api: AsyncClient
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
    for query in ("", "?at_work=true", f"?project={project.project_id}"):
        (listed_run,) = (await api.get(f"/api/runs{query}")).json()
        assert listed_run["purpose"] is None
    (hidden,) = await upkeep.runs()
    assert (await api.get(f"/api/runs/{hidden.id}")).status_code == 200
    # Its console hears of the thread for work alone.
    run, console = await project.brief()
    assert "Upkeep" not in console.overview
    assert run is not None


async def test_a_person_enters_nothing_there(upkeep: Any, api: AsyncClient) -> None:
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
    upkeep: Any, threads: Threads
) -> None:
    await upkeep.fill()
    await upkeep.end()
    console: UUID = upkeep.project.console
    assert await threads.runs(console) == []
    entries = await upkeep.project.entries()
    assert len(entries) == 3


@pytest.mark.parametrize("works", [False, True])
async def test_a_project_that_is_archived_stops_its_upkeep(
    works: bool, upkeep: Any, api: AsyncClient
) -> None:
    """It shows as one at rest, so nothing that a person sees holds it."""
    await upkeep.fill()
    if works:
        await upkeep.begin()
    assert await upkeep.states() == [RunState.RUNNING if works else RunState.OPENED]
    (shown,) = (await api.get("/api/overview/projects")).json()["projects"]
    assert (shown["standing"], shown["last_run_at"]) == ("at_rest", None)
    assert (await api.get("/api/runs?at_work=true")).json() == []
    url = f"/api/projects/{upkeep.project.project_id}"
    answer = await api.post(f"{url}/archive")
    assert answer.status_code == 200, answer.text
    (stopped,) = await upkeep.runs()
    assert (stopped.stopped_by_user, stopped.entered_by_user) == (None, None)
    # None follows it, neither now nor when the project comes back.
    assert await upkeep.states() == [RunState.STOPPED]
    answer = await api.post(f"{url}/take-back", json={})
    assert answer.status_code == 200, answer.text
    assert await upkeep.states() == [RunState.STOPPED]
    await upkeep.write(TEXT)
    assert await upkeep.states() == [RunState.STOPPED, RunState.OPENED]


async def test_a_project_that_stays_goes_on_with_its_upkeep(
    upkeep: Any, api: AsyncClient
) -> None:
    await upkeep.fill()
    await upkeep.project.begin(await upkeep.project.thread())
    url = f"/api/projects/{upkeep.project.project_id}/archive"
    refused = await api.post(url)
    assert refused.status_code == 409
    said = "The project has open work. Runs at work: 1."
    assert refused.json()["detail"] == said
    assert await upkeep.states() == [RunState.OPENED]


async def test_an_archived_project_gets_none(
    upkeep: Any, projects: Projects, catalog: Catalog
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
    upkeep: Any, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Catalog, "type", lambda self, name: None)
    await upkeep.fill()
    assert await upkeep.states() == []
    assert "there is no type directory-writer" in caplog.text

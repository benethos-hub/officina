"""The console of a project hears of the files that a thread saved."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.files import FileSaved, SavePart
from benethos_officina_common.messaging.tree import Answer
from benethos_officina_common.states import NoticeReason
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.shared.notices import (
    NewNotice,
)
from given_messages import given
from given_runs import open_as_coordinator

Work = Callable[[UUID], Awaitable[Any]]


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The same types. The first agent of every run saves files, also in a console."""
    others = [catalog.type(name) for name in ("coordinator", "helper")]
    saving = {"tools": ("save_text",)}
    return Catalog(
        [
            one.model_copy(update=saving)
            for one in (catalog.root, *others)
            if one is not None
        ]
    )


class Yard:
    """A project whose console hears of its threads."""

    def __init__(
        self,
        api: AsyncClient,
        agent_files: AgentFiles,
        threads: Threads,
        work: Work,
        console: UUID,
        database: Database,
    ) -> None:
        self._api = api
        self._files = agent_files
        self._threads = threads
        self._work = work
        self.console = console
        self._database = database

    async def thread(self, title: str) -> UUID:
        project = (await self._threads.one(self.console)).project_id
        return await open_as_coordinator(self._database, project, title)

    async def begin(self, thread_id: UUID, *names: str) -> Any:
        """Enter a run and let it begin. Its agent saves files. Return its agents."""
        return await self.goes_on(await self._threads.enter(thread_id, "a"), *names)

    async def goes_on(self, run_id: UUID, *names: str) -> Any:
        """Let the run begin that is next in its line. The rest is as in ``begin``."""
        family = await self._work(run_id)
        for name in names:
            part = given(
                SavePart,
                agent_id=family.root,
                turn=1,
                file_id=uuid4(),
                name=name,
                size=1,
                number=1,
                content=b"a",
            )
            assert isinstance(await self._files.save_part(part), FileSaved)
        return family

    async def told(self) -> list[list[tuple[str, list[tuple[str, int]]]]]:
        """Return each run of the console with its notices.

        A notice is its reason and the files, each with its name and its version.
        """
        runs = (await self._api.get(f"/api/threads/{self.console}/runs")).json()
        return [
            [
                (
                    notice["reason"],
                    [(file["name"], file["version"]) for file in notice["files"]],
                )
                for notice in run["notices"]
            ]
            for run in runs
        ]


@pytest.fixture
def yard(
    api: AsyncClient,
    agent_files: AgentFiles,
    threads: Threads,
    work: Work,
    console: UUID,
    database: Database,
) -> Yard:
    return Yard(api, agent_files, threads, work, console, database)


async def test_a_notice_has_what_its_thread_saved_since_the_end_before(
    yard: Yard, api: AsyncClient, threads: Threads
) -> None:
    # The console works, so that both notices come into one run.
    at_work = await yard.begin(yard.console, "plan.md")
    cars, bicycles = [await yard.thread(title) for title in ("Cars", "Bicycles")]
    before = await yard.begin(cars, "old.md")
    await before.finish(before.root)
    await at_work.finish(at_work.root)
    (_, waiting) = await yard.told()
    assert waiting == [("finished", [("old.md", 1)])]
    for thread_id, names in (
        (cars, ("report.md", "fees.csv", "report.md")),
        (bicycles, ("report.md",)),
    ):
        family = await yard.begin(thread_id, *names)
        await family.finish(family.root)
    *_, told = await yard.told()
    assert told == [
        ("finished", [("report.md", 1), ("fees.csv", 1), ("report.md", 2)]),
        ("finished", [("report.md", 3)]),
    ]
    # What the coordinator saved itself stands with its run.
    first, *_ = (await api.get(f"/api/threads/{yard.console}/runs")).json()
    assert [one["name"] for one in first["files"]] == ["plan.md"]
    # A thread that is no console is told nothing.
    assert [run.notices for run in await threads.runs(cars)] == [(), ()]


async def test_a_notice_names_the_thread_of_a_file(
    yard: Yard, api: AsyncClient
) -> None:
    family = await yard.begin(await yard.thread("Cars"), "report.md")
    await family.finish(family.root)
    (run,) = (await api.get(f"/api/threads/{yard.console}/runs")).json()
    (notice,) = run["notices"]
    (file,) = notice["files"]
    assert (file["thread"], file["thread_id"]) == ("Cars", notice["thread_id"])
    assert (file["kind"], file["size"]) == ("text/markdown", 1)
    assert (file["run_id"], file["belongs_to"]) == (notice["run_id"], "results")


async def test_what_a_run_saved_that_ends_in_the_line_comes_with_the_next_end(
    yard: Yard, threads: Threads
) -> None:
    cars = await yard.thread("Cars")
    first = await yard.begin(cars, "cars.md")
    second = await threads.enter(cars, "b")
    await first.finish(first.root)
    # The thread goes on, so the console is not told of it.
    assert await yard.told() == []
    family = await yard.goes_on(second, "fees.csv", "cars.md")
    await family.finish(family.root)
    both = [("cars.md", 1), ("fees.csv", 1), ("cars.md", 2)]
    assert await yard.told() == [[("finished", both)]]
    # What came with one end does not come with the next one.
    third = await yard.begin(cars, "plan.md")
    await third.finish(third.root)
    assert (await yard.told())[1] == [("finished", [("plan.md", 1)])]


async def test_a_question_has_no_files_and_the_end_has_them(
    yard: Yard, messages: Messages
) -> None:
    family = await yard.begin(await yard.thread("Cars"), "report.md")
    await family.ask(family.root, "Which ones?")
    await family.wait("ask")
    assert await yard.told() == [[("asks", [])]]
    await messages.send_as_person(Answer(to=family.root, text="All."))
    await family.begin(family.root)
    await family.finish(family.root)
    ended = [("finished", [("report.md", 1)])]
    assert ended in await yard.told()


async def test_a_run_without_success_has_its_files_too(yard: Yard, runs: Runs) -> None:
    failed = await yard.begin(await yard.thread("Cars"), "cars.md")
    await failed.fail(failed.root)
    stopped = await yard.begin(await yard.thread("Bicycles"), "bicycles.md")
    await runs.stop(stopped.run_id)
    told = [notice for run in await yard.told() for notice in run]
    assert told == [
        ("failed", [("cars.md", 1)]),
        ("stopped", [("bicycles.md", 1)]),
    ]


async def test_a_result_that_stayed_out_has_no_files(
    yard: Yard, database: Database
) -> None:
    """The end of the same run was told before, with its files."""
    thread_id = await yard.thread("Cars")
    family = await yard.begin(thread_id, "report.md")
    at_work = await yard.begin(yard.console)
    async with database.transaction() as data:
        reason = NoticeReason.STAYED_OUT
        new = NewNotice(at_work.run_id, family.run_id, reason, "Both changed.")
        await data.notices.add(new)
    assert await yard.told() == [[("stayed_out", [])]]


async def test_a_file_that_was_removed_is_gone_from_the_notice(
    yard: Yard, api: AsyncClient, threads: Threads
) -> None:
    family = await yard.begin(await yard.thread("Cars"), "report.md", "fees.csv")
    await family.finish(family.root)
    project = (await threads.one(yard.console)).project_id
    await api.delete(f"/api/projects/{project}/files/report.md")
    assert await yard.told() == [[("finished", [("fees.csv", 1)])]]


async def test_a_file_that_was_removed_is_gone_from_the_record_of_the_thread(
    yard: Yard, api: AsyncClient, threads: Threads, database: Database
) -> None:
    thread_id = await yard.thread("Cars")
    family = await yard.begin(thread_id, "report.md", "fees.csv")
    await family.finish(family.root)

    async def named() -> tuple[str, ...]:
        async with database.transaction() as data:
            [run] = await data.runs.earlier(thread_id, 2)
        return tuple(run.files)

    assert await named() == ("fees.csv", "report.md")
    project = (await threads.one(yard.console)).project_id
    await api.delete(f"/api/projects/{project}/files/report.md")
    assert await named() == ("fees.csv",)

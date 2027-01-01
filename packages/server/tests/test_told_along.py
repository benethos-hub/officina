"""The coordinator hears of a thread of a person with its next run."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import (
    MAX_OTHER_THREADS,
    ConsoleBriefing,
    Mode,
)
from benethos_officina_common.messaging.turns import BroughtIn
from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.opening import NewTask, enter_run
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.notices import MAX_WAITING_NOTICE
from benethos_officina_server.domain.texts import CUT
from given_messages import usual
from given_runs import open_as_coordinator

Work = Callable[[UUID], Awaitable[Any]]


class Talk:
    """A project in which persons and the coordinator run threads side by side."""

    def __init__(
        self,
        api: AsyncClient,
        database: Database,
        catalog: Catalog,
        threads: Threads,
        work: Work,
        console: UUID,
        project_id: UUID,
    ) -> None:
        self.api = api
        self._database = database
        self._catalog = catalog
        self._threads = threads
        self._work = work
        self.console = console
        self.project_id = project_id

    async def thread(self, title: str, by: Author = Author.PERSON) -> UUID:
        if by == Author.PERSON:
            return (await self._threads.open(self.project_id, title, None)).id
        return await open_as_coordinator(self._database, self.project_id, title)

    async def ends(
        self, thread: UUID, answer: str = "done", by: Author = Author.PERSON
    ) -> UUID:
        """Let a run of a thread work to its end. ``by`` enters it."""
        if by == Author.PERSON:
            run_id = await self._threads.enter(thread, "Count.")
        else:
            async with self._database.transaction() as data:
                known = await data.threads.lock(thread)
                assert known is not None
                task = NewTask(text="Count.", by=by)
                run_id, _ = await enter_run(data, self._catalog, known, task)
        family = await self._work(run_id)
        await family.finish(family.root, answer)
        return run_id

    async def fails(self, thread: UUID) -> None:
        family = await self._work(await self._threads.enter(thread, "Count."))
        await family.fail(family.root)

    async def asks(self, text: str = "How do things stand?") -> ConsoleBriefing:
        """Let a run of the coordinator work that a text of a person begins.

        Return what it was told.
        """
        return await self._worked(await self._threads.enter(self.console, text))

    async def coordinates(self) -> ConsoleBriefing:
        """The same with the run that began by itself."""
        runs = await self._threads.runs(self.console)
        (at_work,) = [one for one in runs if one.state == "opened"]
        return await self._worked(at_work.id)

    async def _worked(self, run_id: UUID) -> ConsoleBriefing:
        family = await self._work(run_id)
        briefing = await family.briefing()
        await family.finish(family.root)
        assert briefing.console is not None
        return briefing.console  # type: ignore[no-any-return]

    async def told(self) -> list[list[tuple[str, str, bool]]]:
        """Return the notices of each run of the console, as a page gets them."""
        runs = await self.api.get(f"/api/threads/{self.console}/runs")
        return [
            [(one["thread"], one["reason"], one["wakes"]) for one in run["notices"]]
            for run in runs.json()
        ]


@pytest.fixture
async def talk(
    api: AsyncClient,
    database: Database,
    catalog: Catalog,
    threads: Threads,
    work: Work,
    console: UUID,
) -> Talk:
    project_id = (await threads.one(console)).project_id
    return Talk(api, database, catalog, threads, work, console, project_id)


async def test_the_end_of_a_thread_of_a_person_comes_with_the_next_run(
    talk: Talk,
) -> None:
    cars = await talk.thread("Count cars")
    await talk.ends(cars, "There are 12.")
    assert await talk.told() == []
    told = await talk.asks()
    assert told.notices is None
    assert told.other_threads == (
        "Thread count-cars: Count cars. Opened by a person. Run 1 has finished with"
        " this answer:\nThere are 12."
    )
    # It is told of each end once.
    assert (await talk.asks()).other_threads is None
    assert await talk.told() == [[("Count cars", "finished", False)], []]


async def test_of_each_thread_the_newest_end_is_told(talk: Talk) -> None:
    cars, bicycles = [await talk.thread(one) for one in ("Cars", "Bicycles")]
    await talk.ends(cars, "There are 12.")
    await talk.ends(bicycles, "There are 7.")
    await talk.ends(cars, "There are 13.")
    told = (await talk.asks()).other_threads
    assert told is not None
    assert "There are 12." not in told
    assert told.index("There are 7.") < told.index("There are 13.")


async def test_it_reads_the_beginning_of_a_long_answer(talk: Talk) -> None:
    await talk.ends(await talk.thread("Count cars"), "a" * 4_000)
    told = (await talk.asks()).other_threads
    assert told is not None
    _, answer = told.split("\n", 1)
    assert answer == "a" * (MAX_WAITING_NOTICE - len(CUT)) + CUT


async def test_what_waits_in_many_threads_is_shortened(talk: Talk) -> None:
    for number in range(40):
        await talk.ends(await talk.thread(f"Count {number}"), "a" * 600)
    told = (await talk.asks()).other_threads
    assert told is not None
    assert len(told) <= MAX_OTHER_THREADS
    assert told.startswith("The oldest ")
    assert "Count 39" in told


async def test_a_run_that_the_server_begins_takes_along_what_waits(talk: Talk) -> None:
    await talk.ends(await talk.thread("Cars"), "There are 12.")
    own = await talk.thread("Bicycles", by=Author.COORDINATOR)
    await talk.ends(own, "There are 7.")
    told = await talk.coordinates()
    assert told.notices is not None
    assert told.other_threads is not None
    # The coordinator was woken for one of them. So the two stand apart.
    assert told.notices.startswith("Thread bicycles: Bicycles. Opened by you. It is at")
    assert told.other_threads.startswith("Thread cars: Cars. Opened by a person. Run 1")
    assert await talk.told() == [
        [("Cars", "finished", False), ("Bicycles", "finished", True)]
    ]


async def test_what_happens_while_it_works_comes_with_the_run_after_it(
    talk: Talk, threads: Threads, work: Work
) -> None:
    family = await work(await threads.enter(talk.console, "Plan it."))
    await talk.ends(await talk.thread("Cars"))
    assert (await family.briefing()).console.other_threads is None
    # No run waits behind it for that.
    assert await talk.told() == [[]]
    await family.finish(family.root)
    assert await talk.told() == [[]]
    assert (await talk.asks()).other_threads is not None


async def test_a_task_of_the_coordinator_makes_a_thread_one_of_its_own(
    talk: Talk,
) -> None:
    cars = await talk.thread("Cars")
    await talk.ends(cars, by=Author.COORDINATOR)
    assert (await talk.coordinates()).notices is not None
    # That stays so, whoever enters the next task.
    await talk.ends(cars)
    assert (await talk.coordinates()).notices is not None


async def test_a_question_wakes_it_in_every_thread(
    talk: Talk, threads: Threads, work: Work, projects: Projects
) -> None:
    """It answers in a thread of a person too, unless that is for a person."""
    await projects.change(talk.project_id, questions=Mode.AUTO)
    family = await work(await threads.enter(await talk.thread("Cars"), "Count."))
    await family.ask(family.root, "Which ones?")
    await family.wait("ask")
    assert await talk.told() == [[("Cars", "asks", True)]]


async def test_a_line_that_goes_on_by_then_is_not_told(
    talk: Talk, threads: Threads
) -> None:
    cars, bicycles = [await talk.thread(one) for one in ("Cars", "Bicycles")]
    for thread in (cars, bicycles):
        await talk.fails(thread)
    await threads.go_on(cars)
    told = (await talk.asks()).other_threads
    assert told is not None
    assert told.startswith("Thread bicycles: Bicycles. Opened by a person. Its line is")
    assert "Cars" not in told


async def test_a_run_that_folds_takes_nothing_along(talk: Talk) -> None:
    await talk.asks()
    await talk.ends(await talk.thread("Cars"))
    path = f"/api/projects/{talk.project_id}/console/fold"
    assert (await talk.api.post(path, json={})).status_code == 201
    folds = await talk.coordinates()
    assert (folds.folds, folds.other_threads) == (True, None)
    assert (await talk.asks()).other_threads is not None


async def test_a_coordinator_without_notices_is_told_nothing(
    talk: Talk, projects: Projects
) -> None:
    await projects.change(talk.project_id, notices=False)
    await talk.ends(await talk.thread("Cars"))
    assert (await talk.asks()).other_threads is None


@pytest.fixture
async def yard(yard_of: Callable[..., Awaitable[Any]]) -> Any:
    """A project whose results move the branch that threads start from."""
    return await yard_of(makes_repository=True)


async def _takes(yard: Any, results: Results, state: str) -> UUID:
    """Let a person take the result of a thread, and a worker answer with a state."""
    thread = await yard.thread("Count cars")
    await yard.run(thread, "0a" * 20)
    await yard.close(thread)
    await _answers(yard, results, state)
    return thread  # type: ignore[no-any-return]


async def _answers(yard: Any, results: Results, state: str) -> None:
    (task,) = await yard.handed_out()
    fields = {"task": task.id, "state": state, "branch": "main"}
    said = BroughtIn.model_validate(usual(BroughtIn) | fields)
    await results.brought_in(said)


async def _next(yard: Any, threads: Threads, work: Work) -> str | None:
    """Return what the coordinator reads of the threads of persons in its next run."""
    (console,) = [
        one
        for one in await threads.of_project(yard.project_id)
        if one.kind == "console"
    ]
    assert await threads.runs(console.id) == []
    family = await work(await threads.enter(console.id, "How do things stand?"))
    return (await family.briefing()).console.other_threads  # type: ignore[no-any-return]


async def test_a_result_of_a_person_that_stays_out_wakes_nobody(
    yard: Any, results: Results, threads: Threads, work: Work
) -> None:
    await _takes(yard, results, "in_use")
    told = await _next(yard, threads, work)
    assert told is not None
    # It takes the place of the end of the run, which happened before.
    assert told.startswith(
        "Thread count-cars: Count cars. Opened by a person. Its result was taken and"
        " could not be brought into the start of new threads."
    )
    assert told.count("Thread count-cars") == 1


async def test_a_result_that_arrives_after_all_is_not_told_as_missing(
    yard: Any, results: Results, threads: Threads, work: Work
) -> None:
    thread = await _takes(yard, results, "in_use")
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.is_success, answer.text
    await _answers(yard, results, "brought_in")
    # The list of the threads says that new threads start with it.
    assert await _next(yard, threads, work) is None

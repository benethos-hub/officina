"""The server keeps where a run starts and what it left in the repository."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_xt_common.messages import TurnOver
from agent_xt_common.messaging.events import (
    BranchStored,
    BranchStoredData,
)
from agent_xt_common.messaging.turns import (
    RemoveReadingCopy,
    Source,
    StartFound,
    StartKept,
    Task,
)
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.copies import source_of
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.domain.runs.reading import StoredRuns
from agent_xt_server.domain.runs.runs import Runs
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.turns.events import Events
from agent_xt_server.domain.turns.turns import Turns

ONE, TWO = "0a" * 20, "0b" * 20
Work = Callable[[UUID], Awaitable[Any]]


@pytest.fixture
async def thread(projects: Projects, threads: Threads) -> UUID:
    project = await projects.enter("parking", "Parking", start_branch="team/next")
    return (await threads.open(project.id, "Count cars", None)).id


def _source(branch: str | None, commit: str | None = None) -> Source:
    return Source(
        repository="Parking", branch=branch, commit=commit, thread_branch=None
    )


@pytest.fixture
def left(events: Events) -> Callable[..., Awaitable[None]]:
    """Report a branch that the first agent of a run left."""

    async def left(
        family: Any, branch: str, commit: str, origin: UUID | None = None
    ) -> None:
        data = BranchStoredData(
            branch=branch, commit=commit, origin=origin, thread=None
        )
        frame = family._frame(family.root)
        await events.take(BranchStored(**frame, data=data))

    return left


async def test_the_first_worker_sets_the_start_of_a_run(
    thread: UUID,
    threads: Threads,
    work: Work,
    turns: Turns,
    published: list[Task],
    stored_runs: StoredRuns,
) -> None:
    run_id = await threads.enter(thread, "a")
    family = await work(run_id)
    assert published[-1].source == _source("team/next")
    found = StartFound(agent_id=family.root, turn=1, branch="team/next", commit=ONE)
    for one in (found, found.model_copy(update={"branch": None, "commit": TWO})):
        assert await turns.start_found(one) == StartKept(commit=ONE)
    run = await stored_runs.run(run_id)
    assert (run.start_branch, run.start_commit) == ("team/next", ONE)
    # A child that begins later starts at the same commit.
    await family.spawn("one")
    await family.new_tasks()
    assert published[-1].source == _source(None, ONE)

    for stale in (
        found.model_copy(update={"turn": 2}),
        found.model_copy(update={"agent_id": uuid4()}),
    ):
        assert await turns.start_found(stale) == TurnOver()


async def test_a_run_starts_at_the_last_branch_that_a_run_left(
    thread: UUID,
    threads: Threads,
    work: Work,
    left: Callable[..., Awaitable[None]],
    database: Database,
    stored_runs: StoredRuns,
) -> None:
    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    family = await work(first)
    # What went into the copy of another agent is not in the repository.
    await left(family, "inner", TWO, origin=family.root)
    await left(family, "one", ONE)
    await left(family, "beside", TWO)
    await family.finish(family.root)
    run = await stored_runs.run(first)
    assert (run.branch, run.commit) == ("one", ONE)
    family = await work(second)
    await family.finish(family.root)
    async with database.transaction() as data:
        assert await source_of(data, third) == _source("one")


async def test_a_run_without_a_repository_has_no_source(
    projects: Projects, threads: Threads, runs: Runs, database: Database
) -> None:
    project = await projects.enter("reading")
    thread = await threads.open(project.id, "Read", None)
    ids = [await threads.enter(thread.id, "a"), await runs.start("b")]
    async with database.transaction() as data:
        assert [await source_of(data, one) for one in ids] == [None, None]


async def test_the_files_of_a_run_are_removed_once_it_has_ended(
    thread: UUID,
    projects: Projects,
    threads: Threads,
    runs: Runs,
    work: Work,
    tasks: Tasks,
    to_remove: list[RemoveReadingCopy],
) -> None:
    async def removed() -> list[UUID]:
        to_remove.clear()
        await tasks.publish()
        return [one.run_id for one in to_remove]

    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    family = await work(first)
    assert await removed() == []
    await family.finish(family.root)
    assert await removed() == [first]
    assert await removed() == []
    # A run that is stopped had them too, and one that never began had none.
    await work(second)
    await runs.stop(second)
    await runs.take_out(third)
    assert await removed() == [second]
    # Without a repository there were none.
    project = await projects.enter("reading")
    other = await threads.open(project.id, "Read", None)
    family = await work(await threads.enter(other.id, "a"))
    await family.finish(family.root)
    assert await removed() == []

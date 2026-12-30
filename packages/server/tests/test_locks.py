"""Transactions that need several threads of a project never block each other."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from uuid import UUID

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads

# How long each one waits for the other to hold its run too.
_MEET = 0.3


async def test_two_threads_are_wanted_in_the_opposite_order(
    database: Database, projects: Projects, threads: Threads
) -> None:
    """The end of a run in one thread meets a request of an agent in the other."""
    project = await projects.enter("parking")
    first, second = [
        (await threads.open(project.id, title, None)).id for title in ("One", "Two")
    ]
    runs = {one: await threads.enter(one, "a task") for one in (first, second)}
    holds = {one: asyncio.Event() for one in runs}
    done: list[UUID] = []

    async def hold(one: UUID, other: UUID) -> None:
        async with database.transaction() as data:
            await data.runs.lock(runs[one])
            holds[one].set()
            with suppress(TimeoutError):
                await asyncio.wait_for(holds[other].wait(), _MEET)
            assert await data.threads.lock(other) is not None
        done.append(one)

    async with asyncio.timeout(10):
        await asyncio.gather(hold(first, second), hold(second, first))
    assert set(done) == {first, second}

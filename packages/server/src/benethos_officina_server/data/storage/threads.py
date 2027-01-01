"""Read and write the threads of the projects."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import asdict
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import ColumnElement, Row, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import (
    Author,
    HeldFor,
    ResultState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.results import (
    RESULTS_OF_THREAD,
    result_of,
    with_results,
)
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.results import thread_results
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.shared.projects import FromChat, NewThread, Thread

# The users who opened and closed a thread, for a query that reads its columns too.
USERS_OF_THREAD = (
    named(threads.c.opened_by_id, "opened_by_user"),
    named(threads.c.closed_by_user_id, "closed_by_user"),
)
_THREADS = with_results(
    select(*by_key(*threads.c), *USERS_OF_THREAD, *RESULTS_OF_THREAD)
)
_NOT_CHECKED = {"checked_at": None, "checked_in": None}


class ThreadTable:
    """The threads of the projects, inside one transaction. A chat is none of them."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, thread: NewThread) -> None:
        await self._connection.execute(
            insert(threads).values(
                **asdict(thread), state=ThreadState.OPEN, notice_runs=0
            )
        )

    async def of_project(self, project_id: UUID) -> list[Thread]:
        """Return the threads of a project, the newest first."""
        return await self._those(threads.c.project_id == project_id)

    async def with_result(
        self, project_id: UUID, states: Collection[ResultState]
    ) -> list[Thread]:
        """Return those whose result of now has one of the states, the newest first."""
        return await self._those(
            threads.c.project_id == project_id, thread_results.c.state.in_(states)
        )

    async def _those(self, *which: ColumnElement[bool]) -> list[Thread]:
        rows = await self._connection.execute(
            _THREADS.where(*which).order_by(threads.c.opened_at.desc(), threads.c.id)
        )
        return [thread_of(row) for row in rows]

    async def only_one(
        self, project_id: UUID, kind: Literal[ThreadKind.CONSOLE, ThreadKind.UPKEEP]
    ) -> UUID | None:
        """Return the console of a project, or the thread for its upkeep.

        A project has one of each at most.
        """
        thread_id: UUID | None = await self._connection.scalar(
            select(threads.c.id).where(
                threads.c.project_id == project_id, threads.c.kind == kind
            )
        )
        return thread_id

    async def shorts_of(self, project_id: UUID) -> set[str]:
        """Return the short forms of all threads of a project."""
        shorts = await self._connection.scalars(
            select(threads.c.short).where(threads.c.project_id == project_id)
        )
        return set(shorts)

    async def one(self, thread_id: UUID) -> Thread | None:
        rows = await self._connection.execute(
            _THREADS.where(threads.c.id == thread_id).where(
                threads.c.project_id.is_not(None)
            )
        )
        row = rows.one_or_none()
        return None if row is None else thread_of(row)

    async def lock(self, thread_id: UUID) -> Thread | None:
        """Return a thread and hold back other writers of its line until the end."""
        return await self.one(thread_id) if await self.lock_line(thread_id) else None

    async def lock_line(self, thread_id: UUID) -> bool:
        """Hold back other writers of the line of a thread until the end.

        Say whether it is one of a project. The project is held too, and always before
        the thread. Two transactions that each need several threads of a project never
        wait for each other then. The line of a chat is held in the same way.
        """
        if not await self._lock_project_of(thread_id):
            # The savepoint lets the thread go again when it is no chat any more.
            async with self._connection.begin_nested() as attempt:
                if await self._lock_row(thread_id) is None:
                    return False
                await attempt.rollback()
            await self._lock_project_of(thread_id)
        await self._lock_row(thread_id)
        return True

    async def _lock_project_of(self, thread_id: UUID) -> bool:
        """Say whether a thread has a project, which is held then."""
        project_id = select(threads.c.project_id).where(threads.c.id == thread_id)
        rows = await self._connection.execute(
            select(projects.c.id)
            .where(projects.c.id == project_id.scalar_subquery())
            .with_for_update()
        )
        return rows.one_or_none() is not None

    async def _lock_row(self, thread_id: UUID) -> UUID | None:
        """Hold a thread alone. Return its project, if it has one."""
        project_id: UUID | None = await self._connection.scalar(
            select(threads.c.project_id)
            .where(threads.c.id == thread_id)
            .with_for_update()
        )
        return project_id

    async def close(self, thread_id: UUID, by: UUID | None) -> None:
        """Close a thread. That its result was checked before stays with it."""
        await self._change(thread_id, state=ThreadState.CLOSED, closed_by_user_id=by)

    async def reopen(self, thread_id: UUID) -> None:
        opened = {"state": ThreadState.OPEN, "closed_by_user_id": None}
        await self._change(thread_id, **opened, **_NOT_CHECKED)

    async def set_checked(self, thread_id: UUID, run_id: UUID) -> None:
        """Let the thread wait for a person who confirms its result.

        ``run_id`` is the run of the console in which the coordinator found it right.
        """
        now = func.clock_timestamp()
        await self._change(thread_id, checked_at=now, checked_in=run_id)

    async def forget_check(self, thread_id: UUID) -> None:
        """Take that back, since the thread goes on."""
        await self._change(thread_id, **_NOT_CHECKED)

    async def hold(self, thread_id: UUID, by: UUID, why: HeldFor) -> None:
        """Hold the line behind a run."""
        await self._change(thread_id, held_by=by, held_for=why)

    async def release(self, thread_id: UUID) -> None:
        """Let a line go on. The runs that notices began are counted anew."""
        await self._change(thread_id, held_by=None, held_for=None, notice_runs=0)

    async def count_notice_run(self, thread_id: UUID) -> None:
        """Count one more run of a console that notices began."""
        await self._change(thread_id, notice_runs=threads.c.notice_runs + 1)

    async def count_notice_runs_anew(self, thread_id: UUID) -> None:
        """Begin that count again. A line that is held stays so."""
        await self._change(thread_id, notice_runs=0)

    async def set_branch(self, thread_id: UUID, branch: str) -> None:
        await self._change(thread_id, branch=branch)

    async def _change(self, thread_id: UUID, **fields: object) -> None:
        await self._connection.execute(
            update(threads).where(threads.c.id == thread_id).values(fields)
        )


def thread_of(row: Row[*tuple[Any, ...]]) -> Thread:
    """Make a thread of a row that holds its columns, its users and its results."""
    fields: dict[str, Any] = {
        **{
            name: row._mapping[name]
            for name in threads.c.keys()
            if not name.startswith(("moved_", "closed_by_"))
        },
        "opened_by_user": user_in(row.opened_by_user),
        "closed_by_user": user_in(row.closed_by_user),
        "from_chat": None
        if row.moved_at is None
        else FromChat(after_run=row.moved_after_place, moved_at=row.moved_at),
        "result": result_of(row, "result"),
        "taken_before": result_of(row, "before"),
        "kind": ThreadKind(row.kind),
        "opened_by": Author(row.opened_by),
        "state": ThreadState(row.state),
        "held_for": None if row.held_for is None else HeldFor(row.held_for),
    }
    return Thread(**fields)

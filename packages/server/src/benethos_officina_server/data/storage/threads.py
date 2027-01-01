"""Read and write the threads of the projects."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import UUID

from sqlalchemy import Row, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import (
    Author,
    HeldFor,
    ResultReason,
    ResultState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.shared.records import FromChat, NewThread, Thread
from benethos_officina_server.shared.results import MadeRequest, StoredResult

# The users who opened and closed a thread and who confirmed its result, for a query
# that reads its columns too.
USERS_OF_THREAD = (
    named(threads.c.opened_by_id, "opened_by_user"),
    named(threads.c.closed_by_user_id, "closed_by_user"),
    named(threads.c.result_asked_by_user_id, "confirmed_by_user"),
)
_THREADS = select(*by_key(*threads.c), *USERS_OF_THREAD)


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
        rows = await self._connection.execute(
            _THREADS.where(threads.c.project_id == project_id).order_by(
                threads.c.opened_at.desc(), threads.c.id
            )
        )
        return [thread_of(row) for row in rows]

    async def one(self, thread_id: UUID) -> Thread | None:
        rows = await self._connection.execute(
            _THREADS.where(threads.c.id == thread_id).where(
                threads.c.project_id.is_not(None)
            )
        )
        row = rows.one_or_none()
        return None if row is None else thread_of(row)

    async def lock(self, thread_id: UUID) -> Thread | None:
        """Return a thread and hold back other writers of its line until the end.

        Its project is held too, and always before the thread. Two transactions
        that each need several threads of a project never wait for each other then.
        The line of a chat is held in the same way. It has no project.
        """
        if not await self._lock_project_of(thread_id):
            # The savepoint lets the thread go again when it is no chat any more.
            async with self._connection.begin_nested() as attempt:
                await self._lock_row(thread_id)
                if await self.one(thread_id) is None:
                    return None
                await attempt.rollback()
            await self._lock_project_of(thread_id)
        await self._lock_row(thread_id)
        return await self.one(thread_id)

    async def _lock_project_of(self, thread_id: UUID) -> bool:
        """Say whether a thread has a project, which is held then."""
        project_id = select(threads.c.project_id).where(threads.c.id == thread_id)
        rows = await self._connection.execute(
            select(projects.c.id)
            .where(projects.c.id == project_id.scalar_subquery())
            .with_for_update()
        )
        return rows.one_or_none() is not None

    async def _lock_row(self, thread_id: UUID) -> None:
        await self._connection.execute(
            select(threads.c.id).where(threads.c.id == thread_id).with_for_update()
        )

    async def close(self, thread_id: UUID, by: UUID | None) -> None:
        await self._change(thread_id, state=ThreadState.CLOSED, closed_by_user_id=by)

    async def reopen(self, thread_id: UUID) -> None:
        await self._change(thread_id, state=ThreadState.OPEN, closed_by_user_id=None)

    async def hold(self, thread_id: UUID, by: UUID, why: HeldFor) -> None:
        """Hold the line behind a run."""
        await self._change(thread_id, held_by=by, held_for=why)

    async def release(self, thread_id: UUID) -> None:
        """Let a line go on. The runs that notices began are counted anew."""
        await self._change(thread_id, held_by=None, held_for=None, notice_runs=0)

    async def count_notice_run(self, thread_id: UUID) -> None:
        """Count one more run of a console that notices began."""
        await self._change(thread_id, notice_runs=threads.c.notice_runs + 1)

    async def set_branch(self, thread_id: UUID, branch: str) -> None:
        await self._change(thread_id, branch=branch)

    async def ask_result(
        self,
        thread_id: UUID,
        state: ResultState,
        *,
        taken: bool = True,
        by: UUID | None = None,
    ) -> None:
        """Begin anew with the result of a thread. ``taken`` says if it is confirmed.

        ``by`` is the user who confirmed it.
        """
        await self._change(
            thread_id,
            result_state=state,
            result_taken=taken,
            result_commit=None,
            result_branch=None,
            result_reason=None,
            result_said=None,
            result_request_to_merge=None,
            result_asked_at=func.clock_timestamp(),
            result_asked_by_user_id=by,
        )

    async def forget_result(self, thread_id: UUID) -> None:
        """Take a result back, since the thread goes on."""
        names = [name for name in threads.c.keys() if name.startswith("result_")]
        await self._change(thread_id, **dict.fromkeys(names))

    async def set_result_commit(self, thread_id: UUID, commit: str) -> None:
        await self._change(thread_id, result_commit=commit)

    async def end_result(
        self,
        thread_id: UUID,
        state: ResultState,
        branch: str | None = None,
        reason: ResultReason | None = None,
        said: str | None = None,
        request_to_merge: MadeRequest | None = None,
    ) -> None:
        """Store what became of a result, and why it stays out or has no request."""
        made = None if request_to_merge is None else asdict(request_to_merge)
        await self._change(
            thread_id,
            result_state=state,
            result_branch=branch,
            result_reason=reason,
            result_said=said,
            result_request_to_merge=made,
        )

    async def _change(self, thread_id: UUID, **fields: object) -> None:
        await self._connection.execute(
            update(threads).where(threads.c.id == thread_id).values(fields)
        )


def thread_of(row: Row[*tuple[Any, ...]]) -> Thread:
    """Make a thread of a row that holds its columns, and maybe others."""
    fields: dict[str, Any] = {
        **{
            name: row._mapping[name]
            for name in threads.c.keys()
            if not name.startswith(("result_", "moved_", "closed_by_"))
        },
        "opened_by_user": user_in(row.opened_by_user),
        "closed_by_user": user_in(row.closed_by_user),
        "from_chat": None
        if row.moved_at is None
        else FromChat(after_run=row.moved_after_place, moved_at=row.moved_at),
        "result": _result_of(row),
        "kind": ThreadKind(row.kind),
        "opened_by": Author(row.opened_by),
        "state": ThreadState(row.state),
        "held_for": None if row.held_for is None else HeldFor(row.held_for),
    }
    return Thread(**fields)


def _result_of(row: Row[*tuple[Any, ...]]) -> StoredResult | None:
    if row.result_state is None:
        return None
    return StoredResult(
        state=ResultState(row.result_state),
        taken=row.result_taken,
        commit=row.result_commit,
        start_branch=row.result_branch,
        asked_at=row.result_asked_at,
        confirmed_by_user=user_in(row.confirmed_by_user),
        reason=None if row.result_reason is None else ResultReason(row.result_reason),
        said=row.result_said,
        request_to_merge=None
        if row.result_request_to_merge is None
        else MadeRequest(**row.result_request_to_merge),
    )

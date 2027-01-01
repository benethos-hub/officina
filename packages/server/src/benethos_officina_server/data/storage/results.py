"""Read and write what became of the results of the threads."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Row, delete, insert, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.threads import thread_results
from benethos_officina_server.shared.results import MadeRequest, StoredResult

# The result of a thread, for a query that reads the thread and joins its result.
RESULT_OF_THREAD = (
    *(
        one.label(f"result_{one.key}")
        for one in thread_results.c
        if one.key not in ("thread_id", "confirmed_by_user_id")
    ),
    named(thread_results.c.confirmed_by_user_id, "confirmed_by_user"),
)


class ResultTable:
    """The results of the threads, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def ask(
        self,
        thread_id: UUID,
        state: ResultState,
        *,
        taken: bool = True,
        by: UUID | None = None,
    ) -> None:
        """Begin anew with the result of a thread. ``taken`` says if it is confirmed.

        ``by`` is the user who confirmed it. The line of the thread is locked.
        """
        await self.forget(thread_id)
        await self._connection.execute(
            insert(thread_results).values(
                thread_id=thread_id, state=state, taken=taken, confirmed_by_user_id=by
            )
        )

    async def forget(self, thread_id: UUID) -> None:
        """Take a result back, since the thread goes on."""
        await self._connection.execute(
            delete(thread_results).where(thread_results.c.thread_id == thread_id)
        )

    async def set_commit(self, thread_id: UUID, commit: str) -> None:
        await self._change(thread_id, commit=commit)

    async def set_state(
        self,
        thread_id: UUID,
        state: ResultState,
        branch: str | None = None,
        reason: ResultReason | None = None,
        said: str | None = None,
        request_to_merge: MadeRequest | None = None,
    ) -> None:
        """Store what became of a result, and why it stays out or has no request.

        ``branch`` is the one that it is to go into. What is not given is missing then.
        """
        made = request_to_merge
        await self._change(
            thread_id,
            state=state,
            start_branch=branch,
            reason=reason,
            said=said,
            request_number=None if made is None else made.number,
            request_address=None if made is None else made.address,
        )

    async def _change(self, thread_id: UUID, **fields: object) -> None:
        await self._connection.execute(
            update(thread_results)
            .where(thread_results.c.thread_id == thread_id)
            .values(fields)
        )


def result_of(row: Row[*tuple[Any, ...]]) -> StoredResult | None:
    """Make a result of a row that holds its columns. An open thread can have none."""
    if row.result_state is None:
        return None
    made = None
    if row.result_request_number is not None:
        made = MadeRequest(row.result_request_number, row.result_request_address)
    return StoredResult(
        state=ResultState(row.result_state),
        taken=row.result_taken,
        commit=row.result_commit,
        start_branch=row.result_start_branch,
        asked_at=row.result_asked_at,
        confirmed_by_user=user_in(row.confirmed_by_user),
        reason=None if row.result_reason is None else ResultReason(row.result_reason),
        said=row.result_said,
        request_to_merge=made,
    )

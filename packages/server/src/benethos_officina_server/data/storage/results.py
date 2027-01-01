"""Read and write what became of the results of the threads."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from sqlalchemy import (
    FromClause,
    Label,
    Row,
    Select,
    and_,
    delete,
    insert,
    select,
    true,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.results import thread_results
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.shared.results import MadeRequest, StoredResult

# How a query that reads threads finds the result of now of each.
OF_NOW = and_(
    thread_results.c.thread_id == threads.c.id, thread_results.c.counts_to.is_(None)
)
_every = thread_results.alias()
# The newest result of each thread that was taken before it was opened again.
_TAKEN_BEFORE = (
    select(_every)
    .where(_every.c.thread_id == threads.c.id, _every.c.counts_to.is_not(None))
    .order_by(_every.c.counts_to.desc())
    .limit(1)
    .lateral()
)


def _fields_of(results: FromClause, which: str) -> tuple[Label[Any], ...]:
    """Select the fields of a result under names that begin with ``which``."""
    return (
        *(
            one.label(f"{which}_{one.key}")
            for one in results.c
            if one.key not in ("position", "thread_id", "confirmed_by_user_id")
        ),
        named(results.c.confirmed_by_user_id, f"{which}_confirmed_by_user"),
    )


# Both of them, for a query that ``with_results`` joins them to.
RESULTS_OF_THREAD = (
    *_fields_of(thread_results, "result"),
    *_fields_of(_TAKEN_BEFORE, "before"),
)


def with_results(query: Select[Any]) -> Select[Any]:
    """Join both to a query that reads threads."""
    return query.outerjoin(thread_results, OF_NOW).outerjoin(_TAKEN_BEFORE, true())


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
        """Begin anew with the result of now. ``taken`` says if it is confirmed.

        ``by`` is the user who confirmed it. The line of the thread is locked.
        """
        await self.forget(thread_id)
        await self._connection.execute(
            insert(thread_results).values(
                thread_id=thread_id, state=state, taken=taken, confirmed_by_user_id=by
            )
        )

    async def forget(self, thread_id: UUID) -> None:
        """Take the result of now back, since the thread goes on."""
        await self._connection.execute(
            delete(thread_results).where(
                thread_results.c.thread_id == thread_id,
                thread_results.c.counts_to.is_(None),
            )
        )

    async def keep(self, thread_id: UUID, counts_to: int) -> None:
        """Make the result of now an earlier one. It counts for runs up to a place."""
        await self._change(thread_id, counts_to=counts_to)

    async def count_again(self, thread_id: UUID, counts_to: int) -> None:
        """Make such an earlier result the one of now again."""
        await self._connection.execute(
            update(thread_results)
            .where(
                thread_results.c.thread_id == thread_id,
                thread_results.c.counts_to == counts_to,
            )
            .values(counts_to=None)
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
            .where(
                thread_results.c.thread_id == thread_id,
                thread_results.c.counts_to.is_(None),
            )
            .values(fields)
        )


def result_of(
    row: Row[*tuple[Any, ...]], which: Literal["result", "before"]
) -> StoredResult | None:
    """Make the result of now, or the one before it, of a row that holds both.

    An open thread can have no result of now. Few threads have one before it.
    """

    def field(name: str) -> Any:
        return row._mapping[f"{which}_{name}"]

    if field("state") is None:
        return None
    made = None
    if field("request_number") is not None:
        made = MadeRequest(field("request_number"), field("request_address"))
    return StoredResult(
        state=ResultState(field("state")),
        taken=field("taken"),
        commit=field("commit"),
        start_branch=field("start_branch"),
        asked_at=field("asked_at"),
        confirmed_by_user=user_in(field("confirmed_by_user")),
        reason=None if field("reason") is None else ResultReason(field("reason")),
        said=field("said"),
        request_to_merge=made,
        counts_to=field("counts_to"),
    )

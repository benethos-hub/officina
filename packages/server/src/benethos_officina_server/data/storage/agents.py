"""Read and write the agents, their steps and their tasks."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Row, Select, case, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.turns import CompactionWish, Step, Workplace
from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.catalog_entries import (
    CatalogEntryTable,
    id_of,
)
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    calls,
    runs,
    steps,
    tasks,
    threads,
)
from benethos_officina_server.shared.agent_states import ENDED
from benethos_officina_server.shared.records import (
    Agent,
    NewAgent,
    StoredTask,
    TaskKind,
)

# What an agent asks the level above, until the answer is there.
_question = (
    select(calls.c.question)
    .where(calls.c.agent_id == agents.c.id)
    .where(calls.c.question.is_not(None), calls.c.outcome.is_(None))
    .correlate(agents)
    .scalar_subquery()
)
_AGENTS = select(
    agents,
    # A question ends with its agent.
    case((agents.c.state.not_in(ENDED), _question)).label("question"),
    named(agents.c.wish_by_user_id, "wish_by_user"),
    named(agents.c.went_on_by_user_id, "went_on_by_user"),
)


class AgentTable:
    """The agents, inside one transaction."""

    def __init__(self, connection: AsyncConnection, entries: CatalogEntryTable) -> None:
        self._connection = connection
        self._entries = entries

    async def add(self, agent: NewAgent, state: AgentState) -> None:
        began_with = (agent.type, agent.workflow, agent.check)
        await self._entries.add(one for one in began_with if one is not None)
        await self._connection.execute(
            insert(agents).values(
                id=agent.id,
                run_id=agent.run_id,
                parent_id=agent.parent_id,
                type_id=id_of(agent.type),
                workflow_id=agent.workflow and id_of(agent.workflow),
                check_id=agent.check and id_of(agent.check),
                workplace_owner_id=agent.workplace and agent.workplace.owner,
                workplace_has_copy=agent.workplace and agent.workplace.has_copy,
                workplace_origin_id=agent.workplace and agent.workplace.origin,
                workplace_start_commit=agent.workplace and agent.workplace.start,
                workplace_keeps_work=agent.workplace and agent.workplace.keeps_work,
                task=agent.task,
                state=state,
                turn=0,
                lost_turns=0,
                input_tokens=0,
                output_tokens=0,
            )
        )

    async def run_of(self, agent_id: UUID) -> UUID | None:
        """Return the id of the run of an agent."""
        run_id: UUID | None = await self._connection.scalar(
            select(agents.c.run_id).where(agents.c.id == agent_id)
        )
        return run_id

    async def lock(self, agent_id: UUID) -> Agent | None:
        """Return an agent and hold back other writers of it until the end."""
        found = await self._read(
            _AGENTS.where(agents.c.id == agent_id).with_for_update(of=agents)
        )
        return found[0] if found else None

    async def one(self, agent_id: UUID) -> Agent | None:
        """Return an agent."""
        found = await self._read(_AGENTS.where(agents.c.id == agent_id))
        return found[0] if found else None

    async def of_run(self, run_id: UUID) -> list[Agent]:
        """Return the agents of a run, the oldest first."""
        return await self._read(
            _AGENTS.where(agents.c.run_id == run_id).order_by(
                agents.c.created_at, agents.c.id
            )
        )

    async def _read(self, query: Select[Any]) -> list[Agent]:
        """Return the agents that a query selects, each with what it began with."""
        rows = (await self._connection.execute(query)).all()
        entries = await self._entries.read(
            one
            for row in rows
            for one in (row.type_id, row.workflow_id, row.check_id)
            if one is not None
        )
        return [_agent(row, entries) for row in rows]

    async def due(self, now: datetime) -> list[tuple[UUID, UUID]]:
        """Return the paused agents that go on by now, each behind its run."""
        rows = await self._connection.execute(
            select(agents.c.run_id, agents.c.id)
            .where(agents.c.state == AgentState.PAUSED, agents.c.goes_on_at <= now)
            .order_by(agents.c.goes_on_at)
        )
        return [(row.run_id, row.id) for row in rows]

    async def change(self, agent: Agent) -> None:
        """Store the state, the turn and the tokens of an agent."""
        await self._connection.execute(
            update(agents)
            .where(agents.c.id == agent.id)
            .values(
                state=agent.state,
                turn=agent.turn,
                turn_request_id=agent.turn_request,
                lost_turns=agent.lost_turns,
                went_on=agent.went_on,
                paused_at=agent.paused_since,
                goes_on_at=agent.goes_on_at,
                went_on_by_user_id=agent.went_on_by_id,
                input_tokens=agent.input_tokens,
                output_tokens=agent.output_tokens,
                context_tokens=agent.context_tokens,
                context_window=agent.context_window,
                compacts_at_tokens=agent.compacts_at,
                wish_id=agent.wish and agent.wish.id,
                wish_keep=agent.wish and agent.wish.keep,
                wish_asked_at=agent.wish and agent.wish.time,
                # Both go with the wish.
                wish_begun=agent.wish and agent.wish_begun,
                wish_by_user_id=agent.wish and agent.wish_by_id,
                branch=agent.branch,
                commit=agent.commit,
            )
        )


class StepTable:
    """The steps of the agents, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, agent_id: UUID, turn: int, step: Step) -> None:
        await self._connection.execute(
            insert(steps).values(
                agent_id=agent_id,
                turn=turn,
                number=step.number,
                sort=step.sort,
                message=step.message,
            )
        )

    async def one(self, agent_id: UUID, number: int) -> tuple[int, Step] | None:
        """Return the turn that stored a step, and the step."""
        rows = await self._connection.execute(
            select(*by_key(*steps.c)).where(
                steps.c.agent_id == agent_id, steps.c.number == number
            )
        )
        row = rows.one_or_none()
        return None if row is None else (row.turn, _step(row))

    async def last_number(self, agent_id: UUID) -> int:
        """Return the number of the last step of an agent, or 0."""
        number: int | None = await self._connection.scalar(
            select(func.max(steps.c.number)).where(steps.c.agent_id == agent_id)
        )
        return number or 0

    async def newest_mark(self, agent_id: UUID) -> int:
        """Return the number of the newest mark in the history of an agent, or 0."""
        number: int | None = await self._connection.scalar(
            select(func.max(steps.c.number)).where(
                steps.c.agent_id == agent_id, steps.c.sort == "mark"
            )
        )
        return number or 0

    async def has_worked(self, agent_id: UUID) -> bool:
        """Say whether an agent did something since its beginning or its newest mark.

        The history begins with one message that is no answer. A mark is one too.
        """
        mark = await self.newest_mark(agent_id)
        count = await self._connection.scalar(
            select(func.count()).where(
                steps.c.agent_id == agent_id,
                steps.c.number > mark,
                steps.c.sort == "message",
            )
        )
        return (count or 0) > (0 if mark else 1)

    async def after(
        self, agent_id: UUID, number: int, *, limit: int, max_bytes: int
    ) -> list[Step]:
        """Return the steps after a number, in their order.

        They hold at most ``max_bytes`` together. A single step may hold more.
        """
        sizes = (
            select(
                steps.c.number,
                steps.c.sort,
                steps.c.message,
                func.sum(func.length(steps.c.message))
                .over(order_by=steps.c.number)
                .label("size"),
                func.row_number().over(order_by=steps.c.number).label("row"),
            )
            .where(steps.c.agent_id == agent_id, steps.c.number > number)
            .subquery()
        )
        rows = await self._connection.execute(
            select(*by_key(sizes.c.number, sizes.c.sort, sizes.c.message))
            .where(or_(sizes.c.size <= max_bytes, sizes.c.row == 1))
            .where(sizes.c.row <= limit)
            .order_by(sizes.c.number)
        )
        return [_step(row) for row in rows]


class TaskTable:
    """The tasks for the workers, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, task_id: UUID, agent_id: UUID, kind: TaskKind) -> None:
        await self._connection.execute(
            insert(tasks).values(id=task_id, agent_id=agent_id, kind=kind, ended=False)
        )

    async def one(self, task_id: UUID) -> StoredTask | None:
        rows = await self._connection.execute(_TASKS.where(tasks.c.id == task_id))
        row = rows.one_or_none()
        return None if row is None else _task(row)

    async def end(self, agent_id: UUID) -> None:
        """Mark the tasks for the turns of an agent as ended."""
        await self._connection.execute(
            update(tasks)
            .where(tasks.c.agent_id == agent_id, tasks.c.kind == "turn")
            .values(ended=True)
        )

    async def end_one(self, task_id: UUID) -> None:
        await self._connection.execute(
            update(tasks).where(tasks.c.id == task_id).values(ended=True)
        )

    async def to_close(self, run_id: UUID) -> dict[UUID, bool]:
        """Return the agents of a run whose copy a task closes.

        The value says whether every such task of the agent has ended.
        """
        rows = await self._connection.execute(
            _TASKS.where(agents.c.run_id == run_id, tasks.c.kind == "close_copy")
        )
        found: dict[UUID, bool] = {}
        for row in rows:
            found[row.agent_id] = row.ended and found.get(row.agent_id, True)
        return found

    async def unended(self, project_id: UUID, kind: TaskKind) -> list[StoredTask]:
        """Return the tasks of one kind in a project that have not ended."""
        rows = await self._connection.execute(
            _TASKS.join(runs, runs.c.id == agents.c.run_id)
            .join(threads, threads.c.id == runs.c.thread_id)
            .where(threads.c.project_id == project_id)
            .where(tasks.c.kind == kind, tasks.c.ended.is_(False))
        )
        return [_task(row) for row in rows]

    async def unpublished(
        self, limit: int, but: Collection[UUID] = ()
    ) -> list[StoredTask]:
        """Return tasks that were never published, the oldest first.

        Those in ``but`` are left out.
        """
        rows = await self._connection.execute(
            _TASKS.where(tasks.c.published_at.is_(None), tasks.c.ended.is_(False))
            .where(tasks.c.id.not_in(but))
            .order_by(tasks.c.created_at)
            .limit(limit)
        )
        return [_task(row) for row in rows]

    async def mark_published(self, task_id: UUID) -> None:
        await self._connection.execute(
            update(tasks)
            .where(tasks.c.id == task_id)
            .values(published_at=func.clock_timestamp())
        )

    async def forget_published(self, kind: TaskKind, age: timedelta) -> None:
        """Let tasks of a kind be published again when it was so long ago.

        Those that have ended stay as they are.
        """
        await self._connection.execute(
            update(tasks)
            .where(tasks.c.kind == kind, tasks.c.ended.is_(False))
            .where(tasks.c.published_at < func.now() - age)
            .values(published_at=None)
        )


_TASKS = select(
    tasks.c.id,
    tasks.c.kind,
    agents.c.run_id,
    tasks.c.agent_id,
    agents.c.workplace_owner_id,
    agents.c.workplace_has_copy,
    agents.c.workplace_origin_id,
    agents.c.workplace_start_commit,
    agents.c.workplace_keeps_work,
    tasks.c.ended,
).join_from(tasks, agents, tasks.c.agent_id == agents.c.id)


def _agent(row: Row[*tuple[Any, ...]], entries: Mapping[UUID, Any]) -> Agent:
    return Agent(
        id=row.id,
        run_id=row.run_id,
        parent_id=row.parent_id,
        type=entries[row.type_id],
        workflow=row.workflow_id and entries[row.workflow_id],
        check=row.check_id and entries[row.check_id],
        workplace=_workplace(row),
        task=row.task,
        created_at=row.created_at,
        state=AgentState(row.state),
        turn=row.turn,
        turn_request=row.turn_request_id,
        lost_turns=row.lost_turns,
        went_on=row.went_on,
        paused_since=row.paused_at,
        goes_on_at=row.goes_on_at,
        went_on_by_id=row.went_on_by_user_id,
        went_on_by_user=user_in(row.went_on_by_user),
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        context_tokens=row.context_tokens,
        context_window=row.context_window,
        compacts_at=row.compacts_at_tokens,
        wish=_wish(row),
        wish_begun=bool(row.wish_begun),
        question=row.question,
        branch=row.branch,
        commit=row.commit,
        wish_by_id=row.wish_by_user_id,
        wish_by_user=user_in(row.wish_by_user),
    )


def _step(row: Row[*tuple[Any, ...]]) -> Step:
    return Step(number=row.number, sort=row.sort, message=row.message)


def _wish(row: Row[*tuple[Any, ...]]) -> CompactionWish | None:
    if row.wish_id is None:
        return None
    return CompactionWish(id=row.wish_id, keep=row.wish_keep, time=row.wish_asked_at)


def _task(row: Row[*tuple[Any, ...]]) -> StoredTask:
    return StoredTask(
        id=row.id,
        kind=row.kind,
        run_id=row.run_id,
        agent_id=row.agent_id,
        workplace=_workplace(row),
        ended=row.ended,
    )


def _workplace(row: Row[*tuple[Any, ...]]) -> Workplace | None:
    if row.workplace_owner_id is None:
        return None
    return Workplace(
        owner=row.workplace_owner_id,
        has_copy=row.workplace_has_copy,
        origin=row.workplace_origin_id,
        start=row.workplace_start_commit,
        keeps_work=row.workplace_keeps_work,
    )

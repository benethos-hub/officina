"""Read what waits for a person, from all runs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Row, Select, Subquery, func, null, select, union_all
from sqlalchemy.ext.asyncio import AsyncConnection

from agent_xt_common.states import AgentState
from agent_xt_server.data.storage.tables import (
    agents,
    calls,
    events,
    projects,
    runs,
    threads,
)
from agent_xt_server.shared.records import StoredCall, WaitingForPerson


class WaitingTable:
    """The questions and the commands that a person has to decide on."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(self, project_id: UUID | None = None) -> list[WaitingForPerson]:
        """Return all of them or those of a project.

        The one that waits longest comes first.
        """
        every = every_waiting()
        query = select(every).order_by(
            every.c.since, every.c.agent_id, every.c.step, every.c.call_id
        )
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        rows = await self._connection.execute(query)
        return [_waiting(row) for row in rows]


def every_waiting() -> Subquery:
    """Select the questions and the commands that wait. A command has no question."""
    call = (calls.c.step, calls.c.call_id, calls.c.command, calls.c.reason)
    nothing = [null().cast(one.type).label(one.name) for one in call]
    questions = _with_run(agents.c.question, *nothing).where(
        # The question of any other agent waits for the agent above it.
        agents.c.parent_id.is_(None),
        agents.c.question.is_not(None),
    )
    commands = (
        _with_run(null().cast(agents.c.question.type).label("question"), *call)
        .join(calls, calls.c.agent_id == agents.c.id)
        .where(calls.c.command.is_not(None), calls.c.outcome.is_(None))
    )
    return union_all(questions, commands).subquery()


def _with_run(*columns: Any) -> Select[Any]:
    """Select the agents that wait, with the run, the thread and the project."""
    since = (
        select(func.max(events.c.time))
        # The run is named for the index.
        .where(events.c.run_id == agents.c.run_id, events.c.agent_id == agents.c.id)
        .where(events.c.kind == "agent_waits")
        .scalar_subquery()
    )
    return (
        select(
            agents.c.id.label("agent_id"),
            agents.c.type["name"].astext.label("agent"),
            agents.c.run_id,
            runs.c.task,
            runs.c.place,
            runs.c.thread_id,
            threads.c.title.label("thread"),
            threads.c.project_id,
            projects.c.name.label("project"),
            since.label("since"),
            *columns,
        )
        .join(runs, runs.c.id == agents.c.run_id)
        .outerjoin(threads, threads.c.id == runs.c.thread_id)
        .outerjoin(projects, projects.c.id == threads.c.project_id)
        .where(agents.c.state == AgentState.WAITING)
    )


def _waiting(row: Row[*tuple[Any, ...]]) -> WaitingForPerson:
    fields: dict[str, Any] = dict(row._mapping)
    step, call_id = fields.pop("step"), fields.pop("call_id")
    command, reason = fields.pop("command"), fields.pop("reason")
    agent_id: UUID = row.agent_id
    call = None
    if call_id is not None:
        call = StoredCall(
            agent_id=agent_id,
            step=step,
            call_id=call_id,
            child_id=None,
            outcome=None,
            result=None,
            command=command,
            reason=reason,
        )
    return WaitingForPerson(**fields, command=call)

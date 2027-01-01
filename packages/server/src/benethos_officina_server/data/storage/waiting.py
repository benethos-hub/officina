"""Read what waits for a person, from all runs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Row,
    Select,
    Subquery,
    func,
    null,
    select,
    true,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import AgentState, HeldFor, RunState, ThreadKind
from benethos_officina_server.data.storage.chats import seen_by
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    calls,
    events,
    runs,
    threads,
)
from benethos_officina_server.shared.records import StoredCall
from benethos_officina_server.shared.waiting import HeldLine, WaitingForPerson


class WaitingTable:
    """The questions, the commands and the held lines that a person has to look at."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(
        self, project_id: UUID | None = None, *, by: UUID | None = None
    ) -> list[WaitingForPerson]:
        """Return all of them that a user sees, or those of a project.

        The one that waits longest comes first.
        """
        every = every_waiting(seen_by(by))
        query = select(every).order_by(
            every.c.since, every.c.agent_id, every.c.step, every.c.call_id
        )
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        rows = await self._connection.execute(query)
        return [_waiting(row) for row in rows]

    async def held_lines(self, project_id: UUID | None = None) -> list[HeldLine]:
        """Return the lines that are held while runs wait in them, in the same order."""
        every = every_held_line()
        query = select(every).order_by(every.c.since, every.c.thread_id)
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        return [_held(row) for row in await self._connection.execute(query)]


def every_waiting(which: ColumnElement[bool] | None = None) -> Subquery:
    """Select the questions and the commands that wait. A command has no question.

    ``which`` is about their threads.
    """
    which = true() if which is None else which
    call = (calls.c.step, calls.c.call_id, calls.c.command, calls.c.reason)
    nothing = [null().cast(one.type).label(one.name) for one in call]
    questions = _with_run(agents.c.question, *nothing).where(
        # The question of any other agent waits for the agent above it.
        agents.c.parent_id.is_(None),
        agents.c.question.is_not(None),
        which,
    )
    commands = (
        _with_run(null().cast(agents.c.question.type).label("question"), *call)
        .join(calls, calls.c.agent_id == agents.c.id)
        .where(calls.c.command.is_not(None), calls.c.outcome.is_(None), which)
    )
    return union_all(questions, commands).subquery()


def every_held_line() -> Subquery:
    """Select the threads whose line is held while at least one run waits in it."""
    in_line = (
        select(
            runs.c.thread_id,
            func.count().label("in_line"),
            func.min(runs.c.opened_at).label("entered_at"),
        )
        .where(runs.c.state == RunState.WAITING)
        .group_by(runs.c.thread_id)
        .subquery()
    )
    last_event = (
        select(events.c.time)
        .where(events.c.run_id == runs.c.id)
        .order_by(events.c.position.desc())
        .limit(1)
        .scalar_subquery()
    )
    return (
        select(
            threads.c.id.label("thread_id"),
            threads.c.title.label("thread"),
            threads.c.kind,
            threads.c.project_id,
            projects.c.name.label("project"),
            threads.c.held_by.label("held_by"),
            runs.c.place,
            runs.c.state,
            threads.c.held_for,
            in_line.c.in_line,
            # A run that is entered behind a line that is held waits from then on. One
            # that was there before waits since the other one ended.
            func.greatest(last_event, in_line.c.entered_at).label("since"),
        )
        .join(in_line, in_line.c.thread_id == threads.c.id)
        .join(runs, runs.c.id == threads.c.held_by)
        .join(projects, projects.c.id == threads.c.project_id)
        .subquery()
    )


def _with_run(*columns: Any) -> Select[Any]:
    """Select the agents that wait, with the run, the thread and the project."""
    # An agent that waits did so with one of its last events.
    since = (
        select(events.c.time)
        .where(events.c.agent_id == agents.c.id, events.c.kind == "agent_waits")
        .order_by(events.c.seq.desc())
        .limit(1)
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


def _held(row: Row[*tuple[Any, ...]]) -> HeldLine:
    fields = dict(row._mapping)
    fields["kind"] = ThreadKind(row.kind)
    fields["state"] = RunState(row.state)
    fields["held_for"] = HeldFor(row.held_for)
    return HeldLine(**fields)

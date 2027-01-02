"""Read what waits for a person, from all runs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Row,
    Subquery,
    and_,
    func,
    or_,
    select,
    true,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import AgentState, HeldFor, RunState, ThreadKind
from benethos_officina_server.data.storage.chats import private_to, seen_by
from benethos_officina_server.data.storage.project_access import (
    in_operable,
    in_owned,
)
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    calls,
    catalog_entries,
    events,
    runs,
    threads,
)
from benethos_officina_server.shared.runs import StoredCall
from benethos_officina_server.shared.waiting import HeldLine, WaitingForPerson


class WaitingTable:
    """The questions, the commands and the held lines that a person has to look at."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(
        self, project_id: UUID | None = None, *, by: UUID | None
    ) -> list[WaitingForPerson]:
        """Return all of them on which a user decides, or those of a project.

        The one that waits longest comes first. Without a user the server reads for
        itself. It then gets no chat, and every project.
        """
        every = every_waiting(seen_by(None) if by is None else waits_for(by))
        query = select(every).order_by(
            every.c.since, every.c.agent_id, every.c.step, every.c.call_id
        )
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        rows = await self._connection.execute(query)
        return [_waiting(row) for row in rows]

    async def held_lines(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[HeldLine]:
        """Return the lines that are held while runs wait in them, in the same order.

        They are those that the user may let go on.
        """
        every = every_held_line()
        query = select(every).where(in_operable(by, every.c.project_id))
        query = query.order_by(every.c.since, every.c.thread_id)
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        return [_held(row) for row in await self._connection.execute(query)]


def waits_for(by: UUID) -> ColumnElement[bool]:
    """Leave the questions and the commands on which a user decides.

    Who lets the agents there work answers a question. A command is for the owner of the
    project or of the chat alone. The calls and their threads have to be in the query.
    """
    project_id, is_question = threads.c.project_id, calls.c.command.is_(None)
    return and_(
        seen_by(by),
        in_operable(by, project_id),
        or_(is_question, in_owned(by, project_id, private_to())),
    )


def every_waiting(which: ColumnElement[bool] | None = None) -> Subquery:
    """Select the open calls with a question or a command, and the run of each.

    ``which`` is about them and their threads.
    """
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
            catalog_entries.c.name.label("agent"),
            agents.c.run_id,
            runs.c.task,
            runs.c.place,
            runs.c.thread_id,
            threads.c.title.label("thread"),
            threads.c.project_id,
            projects.c.name.label("project"),
            since.label("since"),
            calls.c.step,
            calls.c.call_id,
            calls.c.question,
            calls.c.command,
            calls.c.reason,
        )
        .select_from(calls)
        .join(agents, agents.c.id == calls.c.agent_id)
        .join(catalog_entries, catalog_entries.c.id == agents.c.type_id)
        .join(runs, runs.c.id == agents.c.run_id)
        .join(threads, threads.c.id == runs.c.thread_id)
        .outerjoin(projects, projects.c.id == threads.c.project_id)
        .where(
            calls.c.outcome.is_(None),
            calls.c.child_id.is_(None),
            # The question of any other agent waits for the agent above it.
            or_(calls.c.question.is_(None), agents.c.parent_id.is_(None)),
            # Before its turn is over nobody can decide.
            agents.c.state == AgentState.WAITING,
            true() if which is None else which,
        )
        .subquery()
    )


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


def _waiting(row: Row[*tuple[Any, ...]]) -> WaitingForPerson:
    fields: dict[str, Any] = dict(row._mapping)
    of_call = {name: fields.pop(name) for name in ("step", "call_id", "reason")}
    if fields.pop("command") is None:
        return WaitingForPerson(**fields, command=None)
    command = StoredCall(
        agent_id=row.agent_id,
        child_id=None,
        command=row.command,
        outcome=None,
        result=None,
        **of_call,
    )
    return WaitingForPerson(**fields, command=command)


def _held(row: Row[*tuple[Any, ...]]) -> HeldLine:
    fields = dict(row._mapping)
    fields["kind"] = ThreadKind(row.kind)
    fields["state"] = RunState(row.state)
    fields["held_for"] = HeldFor(row.held_for)
    return HeldLine(**fields)

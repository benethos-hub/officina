"""Read and write the runs and their events."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, replace
from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Row,
    Uuid,
    and_,
    case,
    distinct,
    func,
    insert,
    literal,
    or_,
    select,
    union,
    update,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.events import Event, event_from_bytes
from benethos_officina_common.messaging.turns import RemoteState
from benethos_officina_common.states import (
    AgentState,
    Author,
    RunPurpose,
    RunState,
    ThreadKind,
)
from benethos_officina_server.data.storage.chats import private_to, seen_by
from benethos_officina_server.data.storage.named import (
    named,
    user_in,
    user_of_event,
)
from benethos_officina_server.data.storage.project_access import in_readable
from benethos_officina_server.data.storage.run_states import AT_WORK, UNFINISHED
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.files import files, given_files
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import (
    ENDS,
    agents,
    events,
    runs,
    threads,
)
from benethos_officina_server.data.storage.threads import ThreadTable
from benethos_officina_server.shared.runs import (
    EarlierRun,
    Failure,
    NewRun,
    Run,
    RunOfThread,
    StoredEvent,
)

# A run with the title of its thread and the name of its project.
_RUNS = (
    select(
        *by_key(*runs.c),
        threads.c.title.label("thread"),
        threads.c.project_id,
        projects.c.name.label("project"),
        named(runs.c.entered_by_id, "entered_by_user"),
        named(runs.c.stopped_by_user_id, "stopped_by_user"),
        private_to().label("private_to"),
    )
    .join(threads, threads.c.id == runs.c.thread_id)
    # A chat belongs to no project.
    .outerjoin(projects, projects.c.id == threads.c.project_id)
)


class NumberTakenError(Exception):
    """Another event of the same agent has the number of an event."""


class RunTable:
    """The runs, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, run: NewRun) -> None:
        await self._connection.execute(insert(runs).values(asdict(run)))

    async def lock(self, run_id: UUID) -> Run | None:
        """Return a run and hold back other writers of it until the end.

        Its thread is held too, with the project, and always before the run. Two
        that need both never wait for each other then.
        """
        thread_id = await self._connection.scalar(
            select(runs.c.thread_id).where(runs.c.id == run_id)
        )
        if thread_id is not None:
            await ThreadTable(self._connection).lock_line(thread_id)
        return await self._one(run_id, lock=True)

    async def set_state(self, run_id: UUID, state: RunState) -> None:
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(state=state)
        )

    async def stopped_by(self, run_id: UUID, by: UUID | None) -> None:
        """Keep who stopped a run."""
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(stopped_by_user_id=by)
        )

    async def set_place(self, run_id: UUID, place: int) -> None:
        """Move a run in its line. No other run of the thread may have the place."""
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(place=place)
        )

    async def set_start(
        self,
        run_id: UUID,
        branch: str | None,
        commit: str,
        remote: RemoteState | None,
    ) -> None:
        """Store where a run starts and what its remote pointed to then."""
        await self._connection.execute(
            update(runs)
            .where(runs.c.id == run_id)
            .values(
                start_branch=branch,
                start_commit=commit,
                remote_branch=remote and remote.branch,
                remote_commit=remote and remote.commit,
            )
        )

    async def set_branch(self, run_id: UUID, branch: str, commit: str) -> None:
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(branch=branch, commit=commit)
        )

    async def every(
        self,
        project_id: UUID | None = None,
        *,
        at_work: bool,
        by: UUID,
        after: Run | None = None,
        most: int | None = None,
    ) -> list[Run]:
        """Return every run but those for the upkeep of a project, the newest first.

        Those of a chat that ``by`` does not see and of a project that ``by`` does not
        read are left out. A project leaves those of
        the project, and ``at_work`` those that have begun and not ended, or begin next.
        With ``after`` they begin behind that run. At most ``most`` come.
        """
        query = _RUNS.where(
            threads.c.kind != ThreadKind.UPKEEP,
            seen_by(by),
            in_readable(by, threads.c.project_id),
        ).order_by(runs.c.opened_at.desc(), runs.c.id)
        if after is not None:
            at_once = and_(runs.c.opened_at == after.opened_at, runs.c.id > after.id)
            query = query.where(or_(runs.c.opened_at < after.opened_at, at_once))
        if project_id is not None:
            query = query.where(threads.c.project_id == project_id)
        if at_work:
            query = query.where(runs.c.state.in_(AT_WORK))
        rows = await self._connection.execute(query.limit(most))
        return [_run(row) for row in rows]

    async def unfinished(self, project_id: UUID) -> list[Run]:
        """Return the runs of a project that have not ended.

        The one that was entered first comes first.
        """
        rows = await self._connection.execute(
            _RUNS.where(threads.c.project_id == project_id)
            .where(runs.c.state.in_(UNFINISHED))
            .order_by(runs.c.opened_at, runs.c.place, runs.c.id)
        )
        return [_run(row) for row in rows]

    async def unfinished_in(self, thread_ids: Sequence[UUID]) -> list[Run]:
        """Return the runs of some threads that have not ended, in their order there."""
        rows = await self._connection.execute(
            _RUNS.where(runs.c.thread_id.in_(thread_ids))
            .where(runs.c.state.in_(UNFINISHED))
            .order_by(runs.c.place, runs.c.id)
        )
        return [_run(row) for row in rows]

    async def any_started(self, project_id: UUID) -> bool:
        """Say whether a run of a project ever found the commit at which it starts."""
        found = await self._connection.scalar(
            select(runs.c.id)
            .join(threads, threads.c.id == runs.c.thread_id)
            .where(threads.c.project_id == project_id)
            .where(runs.c.start_commit.is_not(None))
            .limit(1)
        )
        return found is not None

    async def of_thread(self, thread_id: UUID) -> list[Run]:
        """Return the runs of a thread in the order of its line."""
        rows = await self._connection.execute(
            _RUNS.where(runs.c.thread_id == thread_id).order_by(runs.c.place)
        )
        return [_run(row) for row in rows]

    async def last_place(self, thread_id: UUID) -> int:
        """Return the place of the last run in the line of a thread, or 0."""
        place: int | None = await self._connection.scalar(
            select(func.max(runs.c.place)).where(runs.c.thread_id == thread_id)
        )
        return place or 0

    async def read_in_thread(self, thread_id: UUID) -> list[RunOfThread]:
        """Return the runs of a thread with how they ended, in the order of its line."""
        other = events.alias()
        message = other.c.data["text"]["text"].astext
        not_taken = (
            select(func.array_agg(aggregate_order_by(message, other.c.position)))
            .where(other.c.run_id == runs.c.id, other.c.kind == "message_not_taken")
            .scalar_subquery()
        )
        first = and_(agents.c.run_id == runs.c.id, agents.c.parent_id.is_(None))
        failed = case((events.c.kind == "agent_failed", events.c.data))
        rows = await self._connection.execute(
            _RUNS.add_columns(
                events.c.data["result"]["text"].astext.label("answer"),
                failed.label("failed"),
                not_taken.label("not_taken"),
                func.coalesce(agents.c.turn > 0, False).label("began"),
            )
            .outerjoin(agents, first)
            .outerjoin(events, _ends(agents.c.id))
            .where(runs.c.thread_id == thread_id)
            .order_by(runs.c.place)
        )
        found = []
        for row in rows:
            fields = _fields(row)
            too_late = tuple(fields.pop("not_taken") or ())
            why = fields.pop("failed")
            failure = why and Failure(why["error"], why["message"]["text"])
            found.append(
                RunOfThread(**fields, failure=failure, messages_not_taken=too_late)
            )
        return found

    async def earlier(self, thread_id: UUID, place: int) -> list[EarlierRun]:
        """Return the runs before a place that began, in the order of the line."""
        below = agents.alias()
        sent = files.alias()
        ended = (AgentState.FAILED, AgentState.STOPPED)
        unfinished = (
            select(
                func.array_agg(aggregate_order_by(below.c.branch, below.c.created_at))
            )
            .where(below.c.run_id == runs.c.id, below.c.state.in_(ended))
            # The others went into the copy of another agent.
            .where(below.c.branch.is_not(None), below.c.workplace_origin_id.is_(None))
            .scalar_subquery()
        )
        saved = (
            select(func.array_agg(distinct(files.c.name)))
            .where(files.c.run_id == runs.c.id, files.c.version.is_not(None))
            .where(files.c.removal.is_(None))
            .scalar_subquery()
        )
        given = (
            select(func.array_agg(aggregate_order_by(sent.c.name, given_files.c.place)))
            .join(given_files, given_files.c.file_id == sent.c.id)
            .where(given_files.c.run_id == runs.c.id)
            .where(sent.c.removal.is_(None))
            .scalar_subquery()
        )
        rows = await self._connection.execute(
            select(
                runs.c.place,
                runs.c.task,
                runs.c.state,
                runs.c.entered_by,
                events.c.data["result"]["text"].astext.label("answer"),
                unfinished.label("unfinished"),
                saved.label("saved"),
                given.label("given"),
            )
            .join(agents, agents.c.run_id == runs.c.id)
            .outerjoin(events, _ends(agents.c.id))
            .where(runs.c.thread_id == thread_id, runs.c.place < place)
            # One that folded a chat did nothing that a later run has to know.
            .where(runs.c.folds_to.is_(None))
            .where(agents.c.parent_id.is_(None), agents.c.turn > 0)
            .order_by(runs.c.place)
        )
        return [
            EarlierRun(
                row.place,
                row.task,
                RunState(row.state),
                row.answer,
                tuple(row.unfinished or ()),
                Author(row.entered_by),
                tuple(row.saved or ()),
                tuple(row.given or ()),
            )
            for row in rows
        ]

    async def one(self, run_id: UUID) -> Run | None:
        return await self._one(run_id, lock=False)

    async def _one(self, run_id: UUID, *, lock: bool) -> Run | None:
        query = _RUNS.where(runs.c.id == run_id)
        rows = await self._connection.execute(
            query.with_for_update(of=runs) if lock else query
        )
        row = rows.one_or_none()
        return None if row is None else _run(row)


class EventTable:
    """The events of the runs, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, event: Event) -> None:
        """Store an event of a stored run and agent.

        Raise ``NumberTakenError`` when another event of its agent has its number.
        """
        position = await self._connection.scalar(
            insert_or_skip(events)
            .values(
                id=event.id,
                run_id=event.run_id,
                agent_id=event.agent_id,
                turn=event.turn,
                seq=event.seq,
                time=event.time,
                kind=event.kind,
                data=event.data.model_dump(mode="json"),
            )
            .on_conflict_do_nothing(index_elements=[events.c.agent_id, events.c.seq])
            .returning(events.c.position)
        )
        if position is None:
            raise NumberTakenError(str(event.id))

    async def is_known(self, event: Event) -> bool:
        """Say whether an event is stored already.

        It is found by its agent and its number, and another event can have that one.
        """
        query = select(events.c.id).where(
            events.c.agent_id == event.agent_id, events.c.seq == event.seq
        )
        stored: UUID | None = await self._connection.scalar(query)
        return stored == event.id

    async def end_of(self, run_id: UUID) -> Event | None:
        """Return the event with which the first agent of a run ended, if any."""
        first = select(agents.c.id).where(
            agents.c.run_id == run_id, agents.c.parent_id.is_(None)
        )
        return await self._end(first.scalar_subquery())

    async def end_of_agent(self, agent_id: UUID) -> Event | None:
        """Return the event with which an agent finished or failed, if any."""
        return await self._end(agent_id)

    async def _end(self, agent_id: UUID | ColumnElement[Any]) -> Event | None:
        rows = await self._connection.execute(
            select(*by_key(*events.c)).where(_ends(agent_id))
        )
        row = rows.one_or_none()
        return None if row is None else _stored_event(row).event

    async def last_number(self, agent_id: UUID) -> int:
        """Return the highest number of an event of an agent, or 0."""
        number: int | None = await self._connection.scalar(
            select(func.max(events.c.seq)).where(events.c.agent_id == agent_id)
        )
        return number or 0

    async def pages_found(self, run_id: UUID) -> list[str]:
        """Return the address of each page that a search of a run returned.

        For a run of a chat these are the pages of all runs of the chat.
        """
        one, other = runs.alias(), runs.alias()
        of_chat = (
            select(other.c.id)
            .join(one, one.c.thread_id == other.c.thread_id)
            .join(threads, threads.c.id == one.c.thread_id)
            .where(one.c.id == run_id, threads.c.kind == ThreadKind.CHAT)
        )
        # One list of runs. With an OR the database would read every event there is.
        of_runs = union(select(literal(run_id, Uuid)), of_chat)
        searches = await self._connection.scalars(
            select(events.c.data["pages"]).where(
                events.c.run_id.in_(of_runs),
                events.c.kind == "web_searched",
            )
        )
        return [page["address"] for pages in searches for page in pages]

    async def branches_left(self, agent_id: UUID) -> list[str]:
        """Return the branches from below that an agent did not merge."""
        names = await self._connection.scalars(
            select(events.c.data["branch"].as_string()).where(
                events.c.agent_id == agent_id, events.c.kind == "branch_left"
            )
        )
        return list(names)

    async def of_run(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order."""
        rows = await self._connection.execute(
            select(*by_key(*events.c), user_of_event())
            .where(events.c.run_id == run_id, events.c.position > after)
            .order_by(events.c.position)
            .limit(limit)
        )
        return [
            replace(_stored_event(row), by_user=user_in(row.by_user)) for row in rows
        ]


def _ends(agent_id: UUID | ColumnElement[Any]) -> ColumnElement[bool]:
    """Say whether an event is the one with which an agent finished or failed."""
    return and_(events.c.agent_id == agent_id, events.c.kind.in_(ENDS))


def _run(row: Row[*tuple[Any, ...]]) -> Run:
    return Run(**_fields(row))


def _fields(row: Row[*tuple[Any, ...]]) -> dict[str, Any]:
    # The one who stopped it is read with the name alone.
    fields = {**row._mapping}
    del fields["stopped_by_user_id"]
    # A run that folds sums up the conversation, and any other one sums up itself.
    folds = row.folds_to is not None
    return {
        **fields,
        "summary": None if folds else row.summary,
        "conversation": row.summary if folds else None,
        "entered_by_user": user_in(row.entered_by_user),
        "stopped_by_user": user_in(row.stopped_by_user),
        "state": RunState(row.state),
        "entered_by": Author(row.entered_by),
        "purpose": None if row.purpose is None else RunPurpose(row.purpose),
    }


def _stored_event(row: Row[*tuple[Any, ...]]) -> StoredEvent:
    message = {
        "id": str(row.id),
        "run_id": str(row.run_id),
        "agent_id": str(row.agent_id),
        "turn": row.turn,
        "seq": row.seq,
        "time": row.time.isoformat(),
        "kind": row.kind,
        "data": row.data,
    }
    return StoredEvent(row.position, event_from_bytes(json.dumps(message).encode()))

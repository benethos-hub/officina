"""Read lists of threads with what is counted of each one."""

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
from sqlalchemy.sql.selectable import LateralFromClause

from benethos_officina_common.states import Author, RunState, ThreadFilter, ThreadKind
from benethos_officina_server.data.storage.outside import is_outside
from benethos_officina_server.data.storage.project_access import (
    in_operable,
    in_owned,
)
from benethos_officina_server.data.storage.results import (
    RESULTS_OF_THREAD,
    with_results,
)
from benethos_officina_server.data.storage.run_states import AT_WORK
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import runs, threads
from benethos_officina_server.data.storage.threads import USERS_OF_THREAD, thread_of
from benethos_officina_server.data.storage.waiting import every_waiting
from benethos_officina_server.data.storage.waiting_pauses import every_waiting_pause
from benethos_officina_server.data.storage.waiting_results import waits_for_person
from benethos_officina_server.shared.projects import (
    LastRun,
    ListedThread,
    Thread,
    ThreadCounts,
    WantedThreads,
)


class ThreadListTable:
    """The threads of a project for a list, without its console."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def page(
        self,
        project_id: UUID,
        wanted: WantedThreads,
        after: Thread | None,
        most: int,
        *,
        by: UUID,
    ) -> list[ListedThread]:
        """Return at most so many threads, the one that was opened last first.

        With ``after`` they begin behind that thread, whether or not it is wanted. The
        filter for what waits leaves those in which the user decides on something.
        """
        every = _counted(project_id, wanted.title, by)
        last = _last_run(every)
        begun = _last_run(every, runs.c.state != RunState.WAITING)
        left = _last_run(every, runs.c.branch.is_not(None))
        query = (
            select(
                every,
                last.c.id.label("last_id"),
                last.c.place.label("last_place"),
                last.c.state.label("last_run_state"),
                last.c.opened_at.label("last_opened_at"),
                begun.c.state.label("last_state"),
                left.c.branch.label("last_branch"),
            )
            .select_from(every)
            .outerjoin(last, true())
            .outerjoin(begun, true())
            .outerjoin(left, true())
            .where(_in_state(every, wanted.state), _by(every, wanted.opened_by))
            .order_by(every.c.opened_at.desc(), every.c.id)
            .limit(most)
        )
        if after is not None:
            query = query.where(
                or_(
                    every.c.opened_at < after.opened_at,
                    and_(every.c.opened_at == after.opened_at, every.c.id > after.id),
                )
            )
        rows = await self._connection.execute(query)
        return [_listed(row) for row in rows]

    async def counts(
        self, project_id: UUID, wanted: WantedThreads, *, by: UUID
    ) -> ThreadCounts:
        """Count what each filter would show a user under the other ones."""
        every = _counted(project_id, wanted.title, by)
        states = [None, *ThreadFilter]
        openers = [None, Author.PERSON, Author.COORDINATOR]
        in_state = _in_state(every, wanted.state)
        of_opener = _by(every, wanted.opened_by)
        row = (
            await self._connection.execute(
                select(
                    *(
                        func.count().filter(of_opener, _in_state(every, one))
                        for one in states
                    ),
                    *(
                        func.count().filter(in_state, _by(every, one))
                        for one in openers
                    ),
                ).select_from(every)
            )
        ).one()
        of_states, of_openers = row[: len(states)], row[len(states) :]
        return ThreadCounts(
            by_state={
                one or "every": n for one, n in zip(states, of_states, strict=True)
            },
            by_opener={
                one or "every": n for one, n in zip(openers, of_openers, strict=True)
            },
        )


def _counted(project_id: UUID, title: str, by: UUID) -> Subquery:
    """Select the threads for work with the numbers of their runs and what waits.

    The runs are counted thread by thread. So a page counts those that it shows alone.
    The numbers are the same for everybody. ``decides`` says whether the user decides on
    what waits there, and ``owns`` whether also on a command.
    """
    of_runs = (
        select(
            func.count().label("runs"),
            func.count().filter(runs.c.state == RunState.WAITING).label("in_line"),
            func.count().filter(runs.c.state.in_(AT_WORK)).label("at_work"),
        )
        .where(runs.c.thread_id == threads.c.id)
        .lateral()
    )
    waits = every_waiting(threads.c.project_id == project_id)
    of_waits = (
        select(
            waits.c.thread_id,
            func.count(waits.c.question).label("questions_waiting"),
            func.count(waits.c.command).label("commands_waiting"),
        )
        .group_by(waits.c.thread_id)
        .subquery()
    )
    pauses = every_waiting_pause(threads.c.project_id == project_id)
    of_pauses = (
        select(pauses.c.thread_id, func.count().label("pauses_waiting"))
        .group_by(pauses.c.thread_id)
        .subquery()
    )
    query = (
        select(
            *by_key(*threads.c),
            *USERS_OF_THREAD,
            *RESULTS_OF_THREAD,
            is_outside().label("outside"),
            waits_for_person().label("result_waits"),
            in_operable(by, threads.c.project_id).label("decides"),
            in_owned(by, threads.c.project_id).label("owns"),
            of_runs,
            *(
                func.coalesce(one, 0).label(one.name)
                for one in (
                    of_waits.c.questions_waiting,
                    of_waits.c.commands_waiting,
                    of_pauses.c.pauses_waiting,
                )
            ),
        )
        .join(projects, projects.c.id == threads.c.project_id)
        .join(of_runs, true())
        .outerjoin(of_waits, of_waits.c.thread_id == threads.c.id)
        .outerjoin(of_pauses, of_pauses.c.thread_id == threads.c.id)
        .where(threads.c.project_id == project_id, threads.c.kind == ThreadKind.WORK)
    )
    if title:
        query = query.where(threads.c.title.icontains(title, autoescape=True))
    return with_results(query).subquery()


def _last_run(every: Subquery, *which: ColumnElement[bool]) -> LateralFromClause:
    """Select the run of each thread that is the last one in its line."""
    return (
        select(runs)
        .where(runs.c.thread_id == every.c.id, *which)
        .order_by(runs.c.place.desc())
        .limit(1)
        .lateral()
    )


def _in_state(every: Subquery, state: ThreadFilter | None) -> ColumnElement[bool]:
    match state:
        case None:
            return true()
        case ThreadFilter.WORKING:
            return every.c.at_work > 0
        case ThreadFilter.WAITING:
            asks, paused = every.c.questions_waiting > 0, every.c.pauses_waiting > 0
            held = and_(every.c.held_by.is_not(None), every.c.in_line > 0)
            waits = or_(asks, paused, held, every.c.result_waits)
            commands = and_(every.c.owns, every.c.commands_waiting > 0)
            return or_(and_(every.c.decides, waits), commands)
        case ThreadFilter.OUTSIDE:
            return every.c.outside
        case ThreadFilter.OPEN | ThreadFilter.CLOSED:
            return every.c.state == state


def _by(every: Subquery, author: Author | None) -> ColumnElement[bool]:
    return true() if author is None else every.c.opened_by == author


def _listed(row: Row[*tuple[Any, ...]]) -> ListedThread:
    last = None
    if row.last_id is not None:
        last = LastRun(
            id=row.last_id,
            place=row.last_place,
            state=RunState(row.last_run_state),
            opened_at=row.last_opened_at,
        )
    return ListedThread(
        thread=thread_of(row),
        runs=row.runs,
        in_line=row.in_line,
        at_work=row.at_work,
        questions_waiting=row.questions_waiting,
        commands_waiting=row.commands_waiting,
        pauses_waiting=row.pauses_waiting,
        last_run=last,
        last_state=None if row.last_state is None else RunState(row.last_state),
        last_branch=row.last_branch,
    )

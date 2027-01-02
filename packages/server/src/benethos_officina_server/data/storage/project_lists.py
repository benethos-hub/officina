"""Read the list of projects with what is counted of each one."""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Subquery,
    and_,
    func,
    not_,
    null,
    or_,
    select,
    true,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import (
    PointLevel,
    PointState,
    ProjectFilter,
    ThreadKind,
)
from benethos_officina_server.data.storage.archives import archive_sizes
from benethos_officina_server.data.storage.outside import threads_outside
from benethos_officina_server.data.storage.project_access import (
    in_operable,
    in_owned,
    in_readable,
)
from benethos_officina_server.data.storage.projects import PROJECTS, project_of
from benethos_officina_server.data.storage.run_states import AT_WORK
from benethos_officina_server.data.storage.tables.memory import points
from benethos_officina_server.data.storage.tables.threads import runs, threads
from benethos_officina_server.data.storage.waiting import (
    every_held_line,
    every_waiting,
    waits_for,
)
from benethos_officina_server.data.storage.waiting_pauses import every_waiting_pause
from benethos_officina_server.data.storage.waiting_results import every_waiting_result
from benethos_officina_server.shared.projects import ListedProject, WantedProjects


class ProjectListTable:
    """The projects for a list, with the numbers of their threads and runs."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(self, wanted: WantedProjects, *, by: UUID) -> list[ListedProject]:
        """Return the wanted projects that a user reads, in the order of the names.

        What waits is counted where the user decides on it.
        """
        every = _counted(wanted.text, by)
        rows = await self._connection.execute(
            select(every)
            .where(_in_state(every, wanted.state))
            .order_by(every.c.name, every.c.created_at)
        )
        return [
            ListedProject(
                project=project_of(row),
                questions_waiting=row.questions_waiting,
                commands_waiting=row.commands_waiting,
                pauses_waiting=row.pauses_waiting,
                threads_waiting=row.threads_waiting,
                lines_waiting=row.lines_waiting,
                results_waiting=row.results_waiting,
                points_waiting=row.points_waiting,
                archive_bytes=int(row.archive_bytes),
                runs_working=row.runs_working,
                threads_working=row.threads_working,
                threads_outside=row.threads_outside,
                last_run_at=row.last_run_at,
            )
            for row in rows
        ]

    async def counts(self, text: str, *, by: UUID) -> Mapping[str, int]:
        """Count what each filter for the state would show a user under a text."""
        every, number = _counted(text, by), func.count()
        states = [None, *ProjectFilter]
        rows = await self._connection.execute(
            select(*(number.filter(_in_state(every, one)) for one in states))
        )
        found = zip(states, rows.one(), strict=True)
        return {one or "every": count for one, count in found}


def _counted(text: str, by: UUID) -> Subquery:
    """Select the projects with the numbers of their runs and what waits."""
    # Nobody asked for the upkeep of a project, and no list shows it.
    is_shown = threads.c.kind != ThreadKind.UPKEEP
    of_work = (
        select(
            threads.c.project_id,
            func.count().label("runs_working"),
            func.count(threads.c.id.distinct()).label("threads_working"),
        )
        .join_from(runs, threads, threads.c.id == runs.c.thread_id)
        .where(runs.c.state.in_(AT_WORK), is_shown)
        .group_by(threads.c.project_id)
        .subquery()
    )
    newest = (
        select(runs.c.opened_at)
        .where(runs.c.thread_id == threads.c.id)
        # A text of a person goes before the notices that wait in a console. So the
        # newest run is the last one of a line or the one before it.
        .order_by(runs.c.place.desc())
        .limit(2)
        .lateral()
    )
    of_newest = (
        select(threads.c.project_id, func.max(newest.c.opened_at).label("last_run_at"))
        .join(newest, true())
        .where(is_shown)
        .group_by(threads.c.project_id)
        .subquery()
    )
    waits = _what_waits(by)
    of_waits = (
        select(
            waits.c.project_id,
            func.count(waits.c.question).label("questions_waiting"),
            func.count(waits.c.command).label("commands_waiting"),
            func.count(waits.c.pause_reason).label("pauses_waiting"),
            func.count(waits.c.thread_id.distinct()).label("threads_waiting"),
            func.count(waits.c.held_for).label("lines_waiting"),
            func.count(waits.c.result_state).label("results_waiting"),
        )
        .group_by(waits.c.project_id)
        .subquery()
    )
    of_points = (
        select(points.c.project_id, func.count().label("points_waiting"))
        .where(points.c.level == PointLevel.PROJECT)
        .where(points.c.state == PointState.OFFERED)
        .where(points.c.for_person.is_(True))
        .where(in_owned(by, points.c.project_id))
        .group_by(points.c.project_id)
        .subquery()
    )
    of_archives = archive_sizes()
    outside = threads_outside()
    of_outside = (
        select(outside.c.project_id, func.count().label("threads_outside"))
        .group_by(outside.c.project_id)
        .subquery()
    )
    numbers = (
        of_waits.c.questions_waiting,
        of_waits.c.commands_waiting,
        of_waits.c.pauses_waiting,
        of_waits.c.threads_waiting,
        of_waits.c.lines_waiting,
        of_waits.c.results_waiting,
        of_points.c.points_waiting,
        of_archives.c.archive_bytes,
        of_work.c.runs_working,
        of_work.c.threads_working,
        of_outside.c.threads_outside,
    )
    projects = PROJECTS.subquery()
    query = (
        select(
            projects,
            *(func.coalesce(one, 0).label(one.name) for one in numbers),
            of_newest.c.last_run_at,
        )
        .outerjoin(of_work, of_work.c.project_id == projects.c.id)
        .outerjoin(of_newest, of_newest.c.project_id == projects.c.id)
        .outerjoin(of_waits, of_waits.c.project_id == projects.c.id)
        .outerjoin(of_points, of_points.c.project_id == projects.c.id)
        .outerjoin(of_archives, of_archives.c.project_id == projects.c.id)
        .outerjoin(of_outside, of_outside.c.project_id == projects.c.id)
        .where(in_readable(by, projects.c.id))
    )
    if text:
        in_text = (
            one.icontains(text, autoescape=True)
            for one in (projects.c.name, projects.c.description)
        )
        query = query.where(or_(*in_text))
    return query.subquery()


def _what_waits(by: UUID) -> Subquery:
    """Select everything in a thread on which a user decides.

    Each stands in the column of its kind.
    """
    asks, held = every_waiting(waits_for(by)), every_held_line()
    pauses, results = every_waiting_pause(), every_waiting_result()
    kinds = (
        (asks, asks.c.question),
        (asks, asks.c.command),
        (held, held.c.held_for),
        (pauses, pauses.c.pause_reason),
        (results, results.c.result_state),
    )
    return union_all(
        *(
            select(
                found.c.project_id,
                found.c.thread_id,
                *(
                    one if found is of else null().cast(one.type).label(one.name)
                    for of, one in kinds
                ),
            ).where(in_operable(by, found.c.project_id))
            for found in (asks, held, pauses, results)
        )
    ).subquery()


def _in_state(every: Subquery, state: ProjectFilter | None) -> ColumnElement[bool]:
    live = every.c.archived_at.is_(None)
    # A line that is held is one of a thread that waits.
    waits = or_(every.c.threads_waiting > 0, every.c.points_waiting > 0)
    works = every.c.runs_working > 0
    match state:
        case None:
            return live
        case ProjectFilter.NEEDS_PERSON:
            return and_(live, waits)
        case ProjectFilter.WORKING:
            return and_(live, works)
        case ProjectFilter.AT_REST:
            return and_(live, not_(waits), not_(works))
        case ProjectFilter.ARCHIVED:
            return not_(live)

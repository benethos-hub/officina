"""Read and write the points of the memory."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict
from typing import Any
from uuid import UUID

from sqlalchemy import Row, and_, insert, or_, select, true, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.memory import (
    Evidence,
    FindingOutcome,
    PointKind,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
    ResultState,
    ThreadKind,
)
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.project_access import in_owned
from benethos_officina_server.data.storage.projects import moves_start
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.memory import point_changes, points
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.results import thread_results
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    catalog_entries,
    runs,
    threads,
)
from benethos_officina_server.shared.memory import (
    Change,
    NewChange,
    NewPoint,
    Origin,
    Point,
)

# The size is for the archives alone.
_POINTS = select(*by_key(*(one for one in points.c if one is not points.c.size)))
_CHANGES = select(
    *by_key(*(one for one in point_changes.c if one is not point_changes.c.size)),
    named(point_changes.c.by_id, "by_user"),
)


class PointTable:
    """The points and what was done with them, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, point: NewPoint, *, for_person: bool = False) -> int:
        """Store a point and return its number.

        ``for_person`` says that a person decides on it.
        """
        fields = asdict(point) | {
            "evidence": _as_json(point.evidence),
            "pinned": False,
            "original_removed": False,
            "for_person": for_person,
            "against_instructions": False,
        }
        rows = await self._connection.execute(
            insert(points).values(fields).returning(points.c.id)
        )
        number: int = rows.scalar_one()
        return number

    async def one(self, number: int) -> Point | None:
        rows = await self._connection.execute(_POINTS.where(points.c.id == number))
        row = rows.one_or_none()
        return None if row is None else _point(row)

    async def lock(self, number: int) -> Point | None:
        """Return a point and hold back other writers of it until the end."""
        rows = await self._connection.execute(
            _POINTS.where(points.c.id == number).with_for_update()
        )
        row = rows.one_or_none()
        return None if row is None else _point(row)

    async def of_agent(self, agent_id: UUID) -> list[Point]:
        """Return the points of an agent in the order in which they came."""
        return await self._of(points.c.agent_id == agent_id)

    async def of_run(
        self, run_id: UUID, *, after: int = 0, most: int | None = None
    ) -> list[Point]:
        """Return the points of all agents of a run in the order in which they came.

        They are those behind ``after``, at most so many.
        """
        of_run = select(agents.c.id).where(agents.c.run_id == run_id)
        of_agents = points.c.agent_id.in_(of_run)
        return await self._of(of_agents, points.c.id > after, most=most)

    async def of_thread(
        self, thread_id: UUID, *, after: int = 0, most: int | None = None
    ) -> list[Point]:
        """Return the points of a thread, those behind ``after``, at most so many.

        The notes in a console are not among them.
        """
        return await self._of(
            points.c.thread_id == thread_id,
            _OF_THREADS,
            points.c.id > after,
            most=most,
        )

    async def notes_in_use(self, thread_id: UUID) -> list[Point]:
        """Return the notes that the coordinator keeps in a console, by age."""
        return await self._of(
            points.c.thread_id == thread_id,
            points.c.kind == PointKind.NOTE,
            points.c.state == PointState.IN_USE,
        )

    async def of_project(self, project_id: UUID) -> list[Point]:
        return await self._of(
            points.c.project_id == project_id, points.c.level == PointLevel.PROJECT
        )

    async def numbers_in(self, project_id: UUID) -> list[int]:
        """Return the numbers of all points of a project, the notes included."""
        query = select(points.c.id).where(points.c.project_id == project_id)
        return list(await self._connection.scalars(query.order_by(points.c.id)))

    async def numbered(self, numbers: Collection[int]) -> list[Point]:
        """Return the points with these numbers that are there."""
        return await self._of(points.c.id.in_(numbers))

    async def in_use(
        self,
        agent_ids: Collection[UUID] = (),
        thread_id: UUID | None = None,
        project_id: UUID | None = None,
    ) -> list[Point]:
        """Return the points in use of these agents and levels, the newest first.

        The notes in a console are not among them.
        """
        of_agents = points.c.level == PointLevel.AGENT
        of_project = points.c.level == PointLevel.PROJECT
        # Without an id a level leaves nothing.
        rows = await self._connection.execute(
            _POINTS.where(points.c.state == PointState.IN_USE)
            .where(
                or_(
                    and_(of_agents, points.c.agent_id.in_(agent_ids)),
                    and_(_OF_THREADS, points.c.thread_id == thread_id),
                    and_(of_project, points.c.project_id == project_id),
                )
            )
            .order_by(points.c.id.desc())
        )
        return [_point(row) for row in rows]

    async def news_for(self, project_id: UUID, run_id: UUID) -> list[Point]:
        """Return what a run of the console is told of, by age.

        These are offers that no earlier run was told of and that no person decides on,
        and questions of the coordinator that a person answered since.
        """
        offered = points.c.state == PointState.OFFERED
        return await self._of(
            points.c.project_id == project_id,
            points.c.level == PointLevel.PROJECT,
            or_(points.c.told_in.is_(None), points.c.told_in == run_id),
            or_(
                and_(offered, points.c.for_person.is_(False)),
                and_(~offered, points.c.question.is_not(None)),
            ),
        )

    async def for_person(self, project_id: UUID | None, *, by: UUID) -> list[Point]:
        """Return the offers that a person decides on, by age.

        They are those of a project, or those of every one outside the archive. The
        owner of a project decides on them, so only the user's own ones are among them.
        """
        live = select(projects.c.id).where(projects.c.archived_at.is_(None))
        which = [
            points.c.level == PointLevel.PROJECT,
            points.c.state == PointState.OFFERED,
            points.c.for_person.is_(True),
            points.c.project_id.in_(live),
            in_owned(by, points.c.project_id),
        ]
        if project_id is not None:
            which.append(points.c.project_id == project_id)
        return await self._of(*which)

    async def give(self, numbers: Collection[int], *, to_person: bool) -> None:
        """Say who decides on offers: a person, or the coordinator of the project."""
        await self._connection.execute(
            update(points).where(points.c.id.in_(numbers)).values(for_person=to_person)
        )

    async def tell(self, numbers: Collection[int], run_id: UUID | None) -> None:
        """Keep that a run of the console was told of points.

        Without a run the next one is told of them again.
        """
        await self._connection.execute(
            update(points).where(points.c.id.in_(numbers)).values(told_in=run_id)
        )

    async def take_back_told(self, run_id: UUID) -> None:
        """Say that a run was told of nothing."""
        await self._connection.execute(
            update(points).where(points.c.told_in == run_id).values(told_in=None)
        )

    async def made_from(self, numbers: Collection[int]) -> list[Point]:
        """Return the points that were made from one of these, one level above it."""
        return await self._of(points.c.made_from.in_(numbers))

    async def took_place_of(self, numbers: Collection[int]) -> dict[int, list[int]]:
        """Return whose place these points took, by their numbers, the oldest first.

        The point of a thread that lost its place with its entry is not among them.
        """
        newer = points.alias()
        rows = await self._connection.execute(
            select(*by_key(points.c.id, points.c.replaced_by))
            .join(newer, newer.c.id == points.c.replaced_by)
            .where(newer.c.id.in_(numbers), newer.c.level == points.c.level)
            .order_by(points.c.id)
        )
        found: dict[int, list[int]] = {}
        for row in rows:
            found.setdefault(row.replaced_by, []).append(row.id)
        return found

    async def decided_by(self, agent_id: UUID, numbers: Collection[int]) -> set[int]:
        """Return on which of these points an agent decided: took it in or left it."""
        rows = await self._connection.execute(
            select(point_changes.c.point_id)
            .where(point_changes.c.agent_id == agent_id)
            .where(point_changes.c.what.in_((PointChange.TAKEN_IN, PointChange.LEFT)))
            .where(point_changes.c.point_id.in_(numbers))
        )
        return set(rows.scalars())

    async def origins_of(self, points: Collection[Point]) -> dict[UUID, Origin]:
        """Return where the points come from, by the agent that found each."""
        return await self.origins(
            {one.found_by for one in points if one.found_by is not None}
        )

    async def origins(self, agent_ids: Collection[UUID]) -> dict[UUID, Origin]:
        """Return where the points come from that these agents found."""
        counts_to = thread_results.c.counts_to
        # A thread that was opened again can have several. The first of them that counts
        # for a run says what became of its work.
        result = (
            select(thread_results)
            .where(thread_results.c.thread_id == runs.c.thread_id)
            .where(or_(counts_to.is_(None), counts_to >= runs.c.place))
            .order_by(counts_to.nulls_last())
            .limit(1)
            .lateral()
        )
        rows = await self._connection.execute(
            select(
                agents.c.id,
                agents.c.run_id,
                catalog_entries.c.name.label("agent"),
                runs.c.place,
                threads.c.id.label("thread_id"),
                threads.c.title.label("thread"),
                threads.c.kind.label("thread_kind"),
                result.c.state.label("result"),
                result.c.taken.label("result_taken"),
                moves_start().label("moves_start"),
            )
            .select_from(agents)
            .join(catalog_entries, catalog_entries.c.id == agents.c.type_id)
            .join(runs, runs.c.id == agents.c.run_id)
            .join(threads, threads.c.id == runs.c.thread_id)
            .outerjoin(projects, projects.c.id == threads.c.project_id)
            .outerjoin(result, true())
            .where(agents.c.id.in_(agent_ids))
        )
        return {
            row.id: Origin(
                id=row.id,
                agent=row.agent,
                run_id=row.run_id,
                place=row.place,
                thread_id=row.thread_id,
                thread=row.thread,
                thread_kind=ThreadKind(row.thread_kind),
                result=None if row.result is None else ResultState(row.result),
                result_taken=row.result_taken,
                moves_start=row.moves_start,
            )
            for row in rows
        }

    async def _of(self, *which: Any, most: int | None = None) -> list[Point]:
        rows = await self._connection.execute(
            _POINTS.where(*which).order_by(points.c.id).limit(most)
        )
        return [_point(row) for row in rows]

    async def change(self, change: NewChange, fields: dict[str, Any]) -> None:
        """Change fields of a point and keep what was done."""
        await self._connection.execute(
            update(points)
            .where(points.c.id == change.point_id)
            .values({name: _as_json(value) for name, value in fields.items()})
        )
        await self.note(change)

    async def note(self, change: NewChange) -> None:
        """Keep what was done with a point that is stored already."""
        before = {name: _as_json(value) for name, value in change.before.items()}
        await self._connection.execute(
            insert(point_changes).values(asdict(change) | {"before": before})
        )

    async def changes_in(self, decision: UUID) -> list[Change]:
        """Return everything that was done in one decision, the oldest first."""
        rows = await self._connection.execute(
            _CHANGES.where(point_changes.c.decision == decision).order_by(
                point_changes.c.position
            )
        )
        return [_change(row) for row in rows]

    async def changes_of(self, *numbers: int) -> list[Change]:
        """Return what was done with these points, the oldest first."""
        rows = await self._connection.execute(
            _CHANGES.where(point_changes.c.point_id.in_(numbers)).order_by(
                point_changes.c.position
            )
        )
        return [_change(row) for row in rows]


# The points of the threads. A note belongs to the coordinator alone. Who wants one asks
# for the notes.
_OF_THREADS = and_(points.c.level == PointLevel.THREAD, points.c.kind != PointKind.NOTE)


def _as_json(value: Any) -> Any:
    """Return evidence as it is stored, and every other field as it is."""
    if isinstance(value, tuple):
        return [one.model_dump(mode="json") for one in value]
    return value


def _evidence(stored: list[dict[str, str]]) -> tuple[Evidence, ...]:
    return tuple(Evidence.model_validate(one) for one in stored)


def _typed(stored: Mapping[str, Any]) -> dict[str, Any]:
    """Return fields of a point with the types that they have in one."""
    return {
        name: value if value is None or name not in _TYPES else _TYPES[name](value)
        for name, value in stored.items()
    }


_TYPES: dict[str, Callable[[Any], Any]] = {
    "level": PointLevel,
    "kind": PointKind,
    "state": PointState,
    "outcome": FindingOutcome,
    "evidence": _evidence,
}


def _point(row: Row[*tuple[Any, ...]]) -> Point:
    return Point(**_typed(row._asdict()))


def _change(row: Row[*tuple[Any, ...]]) -> Change:
    fields: dict[str, Any] = {
        **row._mapping,
        "what": PointChange(row.what),
        "by": PointAuthor(row.by),
        "by_user": user_in(row.by_user),
        "before": _typed(row.before),
    }
    return Change(**fields)

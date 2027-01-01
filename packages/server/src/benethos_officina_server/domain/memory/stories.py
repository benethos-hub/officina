"""Read points for a person, each with everything that was done with it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.points import DoneAbove, WorkMissing
from benethos_officina_common.states import PointChange, PointLevel
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.memory.by_subject import (
    DirectoryNow,
    directory_now,
)
from benethos_officina_server.domain.memory.clearing import Archive, archive_of
from benethos_officina_server.domain.memory.errors import UnknownProjectError
from benethos_officina_server.domain.memory.listing import (
    ChosenPoints,
    WantedPoints,
    choose,
)
from benethos_officina_server.domain.memory.notes import console_in, notes_in
from benethos_officina_server.domain.points.handing_on import goes_up
from benethos_officina_server.domain.points.lines import of_entry, origin_in
from benethos_officina_server.domain.points.pins import characters, pinned_in
from benethos_officina_server.domain.points.places import entries_that_go
from benethos_officina_server.domain.rights import may_see
from benethos_officina_server.domain.runs.reading import UnknownRunError
from benethos_officina_server.domain.runs.states import is_at_end
from benethos_officina_server.shared.memory import Change, Origin, Point
from benethos_officina_server.shared.records import Agent

__all__ = [
    "Change",
    "Origin",
    "PointStories",
    "Story",
    "StoryPage",
    "UnknownPointError",
    "UnknownRunError",
    "WantedPoints",
]


class UnknownPointError(Exception):
    """There is no point with this number."""


@dataclass(frozen=True, kw_only=True)
class Story:
    """A point, what was done with it and who did so."""

    point: Point
    changes: tuple[Change, ...]
    # The agents that had to do with it, by their ids.
    agents: Mapping[UUID, Origin]
    # What the level above did with it, when the point was handed up.
    above: DoneAbove | None
    taken_in_as: int | None
    # The points whose place it took.
    took_place_of: tuple[int, ...]
    # Whether the work that an entry of a project speaks of is not there.
    work_missing: WorkMissing | None
    # What an entry of a project counts when it is pinned.
    characters: int | None


@dataclass(frozen=True, kw_only=True)
class WholeStory:
    """A point with what it was made from, down to the first one."""

    story: Story
    originals: tuple[Story, ...]
    # The entries whose place it takes when a person puts it to use.
    entries: tuple[Story, ...]


@dataclass(frozen=True, kw_only=True)
class StoryPage:
    """Some points of a project with their stories."""

    stories: tuple[Story, ...]
    chosen: ChosenPoints
    pinned_characters: int


class PointStories:
    """Reads the points of the memory from the database."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of_run(
        self,
        run_id: UUID,
        *,
        after: int = 0,
        most: int | None = None,
        by: UUID,
    ) -> list[Story]:
        """Return the points of all agents of a run in the order in which they came.

        They are those behind ``after``, at most so many. Raises ``UnknownRunError``,
        also when ``by`` does not see the run.
        """
        async with self._database.transaction() as data:
            run = await data.runs.one(run_id)
            if run is None or not may_see(by, run.private_to):
                raise UnknownRunError(str(run_id))
            points = await data.points.of_run(run_id, after=after, most=most)
            return await stories_of(data, points)

    async def of_thread(
        self, thread_id: UUID, *, after: int = 0, most: int | None = None
    ) -> list[Story]:
        """Return the points of a thread in the order in which they came.

        They are those behind ``after``, at most so many.
        """
        async with self._database.transaction() as data:
            points = await data.points.of_thread(thread_id, after=after, most=most)
            return await stories_of(data, points)

    async def notes(self, project_id: UUID) -> list[Story]:
        """Return the notes in use of a coordinator, the one changed last first.

        Raise ``UnknownProjectError``.
        """
        async with self._database.transaction() as data:
            console_id = await console_in(data, project_id)
            if console_id is None:
                raise UnknownProjectError(str(project_id))
            notes = await notes_in(data, console_id)
            return await stories_of(data, [one.point for one in notes])

    async def archive(self, project_id: UUID) -> Archive:
        """Say what the archives of a project hold. Raise ``UnknownProjectError``."""
        async with self._database.transaction() as data:
            project = await data.projects.one(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            return await archive_of(data, project_id, project.archive_size)

    async def directory(self, project_id: UUID) -> DirectoryNow:
        """Return what an agent gets of the entries right now.

        Raise ``UnknownProjectError``.
        """
        async with self._database.transaction() as data:
            project = await data.projects.one(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            return await directory_now(data, project)

    async def of_project(
        self, project_id: UUID, wanted: WantedPoints, *, after: int | None, most: int
    ) -> StoryPage:
        """Return points of a project, the newest first and those before ``after``."""
        async with self._database.transaction() as data:
            chosen = await choose(data, project_id, wanted, after=after, most=most)
            stories = await stories_of(data, chosen.points)
            pinned = await characters(data, await pinned_in(data, project_id))
        return StoryPage(
            stories=tuple(stories), chosen=chosen, pinned_characters=pinned
        )

    async def one(self, number: int, *, by: UUID) -> WholeStory:
        """Return a point with its originals. Raise ``UnknownPointError``.

        One of a chat that ``by`` does not see is unknown.
        """
        async with self._database.transaction() as data:
            point = await data.points.one(number)
            if point is None or not await _is_seen(data, point, by):
                raise UnknownPointError(str(number))
            entries = await entries_that_go(data, point)
            chain = [point]
            # A point is made from an older one, so this comes to an end.
            while point is not None and point.made_from is not None:
                point = await data.points.one(point.made_from)
                chain += [] if point is None else [point]
            first, *originals = await stories_of(data, chain)
            return WholeStory(
                story=first,
                originals=tuple(originals),
                entries=tuple(await stories_of(data, entries)),
            )


async def _is_seen(data: Transaction, point: Point, by: UUID | None) -> bool:
    """Say whether a user sees a point.

    No agent of a chat has a memory today. Should one get it, what it marks is for the
    user of the chat alone.
    """
    if point.agent_id is None:
        return True
    run_id = await data.agents.run_of(point.agent_id)
    run = None if run_id is None else await data.runs.one(run_id)
    return run is None or may_see(by, run.private_to)


async def stories_of(data: Transaction, points: Sequence[Point]) -> list[Story]:
    numbers = [one.id for one in points]
    changes = await data.points.changes_of(*numbers)
    of_point: dict[int, list[Change]] = {}
    for change in changes:
        of_point.setdefault(change.point_id, []).append(change)
    took = await data.points.took_place_of(numbers)
    # Of several the newest one counts.
    made = {one.made_from: one.id for one in await data.points.made_from(numbers)}
    ids = {one.agent_id for one in points} | {one.found_by for one in points}
    ids |= {one.agent_id for one in changes}
    origins = await data.points.origins([one for one in ids if one is not None])
    owners = {
        agent.id: agent
        for run_id in {origins[one.agent_id].run_id for one in points if one.agent_id}
        for agent in await data.agents.of_run(run_id)
    }
    stories = []
    for point in points:
        mine = tuple(of_point.get(point.id, ()))
        owner = None if point.agent_id is None else owners[point.agent_id]
        stories.append(
            Story(
                point=point,
                changes=mine,
                agents=origins,
                above=_above(point, mine, owner),
                taken_in_as=made.get(point.id),
                took_place_of=tuple(took.get(point.id, ())),
                work_missing=_work_missing(point, origins),
                characters=_characters(point, origins),
            )
        )
    return stories


def _characters(point: Point, origins: Mapping[UUID, Origin]) -> int | None:
    if point.level != PointLevel.PROJECT:
        return None
    # The end of its line counts as well.
    return len(of_entry(point, origin_in(origins, point))) + 1


def _work_missing(point: Point, origins: Mapping[UUID, Origin]) -> WorkMissing | None:
    if point.level != PointLevel.PROJECT or point.found_by is None:
        return None
    return origins[point.found_by].work_missing


def _above(
    point: Point, changes: Sequence[Change], owner: Agent | None
) -> DoneAbove | None:
    """Say what the level above did with a point that it was handed.

    The one above the first agent of a run is the thread. It takes every point.
    """
    if owner is None or not is_at_end(owner):
        return None
    if owner.parent_id is None:
        handed_on = any(one.what == PointChange.HANDED_ON for one in changes)
        return "handed_on" if handed_on else None
    by_parent = [one.what for one in changes if one.agent_id == owner.parent_id]
    # It can take in what it left before.
    if PointChange.TAKEN_IN in by_parent:
        return "taken_in"
    if PointChange.LEFT in by_parent:
        return "left"
    return "undecided" if goes_up(point) else None

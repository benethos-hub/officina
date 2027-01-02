"""Read the points that wait for the decision of the owner of a project."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.states import PointChange
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.memory.stories import Story, stories_of
from benethos_officina_server.domain.points.places import entries_that_go
from benethos_officina_server.shared.memory import Point


@dataclass(frozen=True, kw_only=True)
class OpenPoint:
    """A point that a person decides on."""

    story: Story
    # Those whose place it takes. When none is in use any more, they are what it speaks
    # of, in the state that they have.
    entries: tuple[Story, ...]


@dataclass(frozen=True, kw_only=True)
class PointQuestion:
    """What a person decides on together.

    That is one point that the coordinator asked about, or all points of a thread in a
    project where a person decides on every one.
    """

    project_id: UUID
    project: str
    # It is missing for what the coordinator marked itself.
    thread_id: UUID | None
    thread: str | None
    # Why the coordinator asks.
    question: str | None
    # The instructions of the project, when the point speaks against them.
    instructions: str | None
    points: tuple[OpenPoint, ...]
    since: datetime


class PointQuestions:
    """Reads the points that wait for a person from the database."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def every(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[PointQuestion]:
        """Return all questions or those of a project, the oldest first.

        They come from the projects of the user ``by``, since the owner of a project
        decides on its points.
        """
        async with self._database.transaction() as data:
            points = await data.points.for_person(project_id, by=by)
            origins = await data.points.origins_of(points)
            together: dict[tuple[object, ...], list[Point]] = {}
            for one in points:
                origin = None if one.found_by is None else origins.get(one.found_by)
                thread = None if origin is None else origin.thread_id
                asked = None if one.question is None else one.id
                together.setdefault((one.project_id, thread, asked), []).append(one)
            questions = [await _question(data, one) for one in together.values()]
        return sorted(questions, key=lambda one: one.since)


async def _question(data: Transaction, points: Sequence[Point]) -> PointQuestion:
    first = points[0]
    stories = await stories_of(data, points)
    project = await data.projects.one(first.project_id)
    if project is None:
        raise LookupError(f"there is no project {first.project_id}")
    found_by = None if first.found_by is None else stories[0].agents.get(first.found_by)
    asked = [one.time for one in stories[0].changes if one.what == PointChange.ASKED]
    return PointQuestion(
        project_id=project.id,
        project=project.name,
        thread_id=None if found_by is None else found_by.thread_id,
        thread=None if found_by is None else found_by.thread,
        question=first.question,
        instructions=project.instructions if first.against_instructions else None,
        points=tuple([await _open(data, one) for one in stories]),
        since=asked[-1] if asked else first.created_at,
    )


async def _open(data: Transaction, story: Story) -> OpenPoint:
    entries = await entries_that_go(data, story.point)
    return OpenPoint(story=story, entries=tuple(await stories_of(data, entries)))

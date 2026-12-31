"""The requests with which a person decides on the memory of a project."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import cast
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.points import (
    EntryChange,
    NewEntry,
    OpenPoint,
    Point,
    PointDecision,
    PointQuestion,
    PointReason,
    PointReturn,
)
from benethos_officina_server.domain.memory import by_person, questions
from benethos_officina_server.domain.memory.stories import (
    PointStories,
    UnknownPointError,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.points import PointId, point_fields
from benethos_officina_server.web.projects import unknown_project

_CHANGES = [Depends(refuse_other_sites)]
_UNKNOWN = {"description": "Unknown point"}


def add_entry_routes(
    app: FastAPI,
    stories: PointStories,
    waiting: questions.PointQuestions,
    memory: by_person.MemoryByPerson,
) -> None:
    """Add the requests that change the memory of a project, and what waits there."""

    async def one(number: int, by: UUID) -> Point:
        return Point(**point_fields((await stories.one(number, by=by)).story))

    @app.get("/api/waiting/points")
    async def list_point_questions(project: UUID | None = None) -> list[PointQuestion]:
        """List the points for the memory of a project that a person decides on.

        No run waits for them. `project` leaves those of a project.
        """
        return [_question(one) for one in await waiting.every(project)]

    @app.post(
        "/api/points/{number}/decision",
        dependencies=_CHANGES,
        responses={
            404: _UNKNOWN,
            409: {"description": "It was decided already, or the words are refused"},
        },
    )
    async def decide_on_point(
        number: PointId, decision: PointDecision, by: By
    ) -> Point:
        """Take an offered point into the memory of its project, or leave it out.

        The first decision holds. The entries in use that the question shows are out of
        date then, unless both hold.
        """
        with refuse_with_reason():
            await memory.decide(
                number, by_person.Verdict(**decision.model_dump()), by=by
            )
        return await one(number, by)

    @app.post(
        "/api/projects/{project_id}/points",
        status_code=201,
        dependencies=_CHANGES,
        responses={
            404: {"description": "Unknown project or point"},
            409: {"description": "The words are refused, or too much is pinned"},
        },
    )
    async def write_entry(project_id: UUID, new: NewEntry, by: By) -> Point:
        """Write an entry into the memory of a project. It is in use at once."""
        fields = {name: getattr(new, name) for name in NewEntry.model_fields}
        with refuse_with_reason():
            number = await memory.write(project_id, by_person.NewEntry(**fields), by=by)
        return await one(number, by)

    @app.patch(
        "/api/points/{number}",
        dependencies=_CHANGES,
        responses={
            404: _UNKNOWN,
            409: {"description": "It is not in use, or what is to change is refused"},
        },
    )
    async def change_entry(number: PointId, change: EntryChange, by: By) -> Point:
        """Change the words, the kind or the pin of an entry in use.

        A field that is left out stays as it is. Of a note only the text can change.
        """
        given = change.model_fields_set - {"why"}
        fields = {name: getattr(change, name) for name in given}
        with refuse_with_reason():
            await memory.change(
                number, why=change.why, by=by, **cast(by_person.EntryFields, fields)
            )
        return await one(number, by)

    @app.post(
        "/api/points/{number}/block",
        dependencies=_CHANGES,
        responses={404: _UNKNOWN, 409: {"description": "It is blocked already"}},
    )
    async def block_point(number: PointId, why: PointReason, by: By) -> Point:
        """Keep a point of a project from every agent, and that of its thread too.

        A point in the same words is blocked when it is offered.
        """
        with refuse_with_reason():
            await memory.block(number, why.reason, by=by)
        return await one(number, by)

    @app.post(
        "/api/points/{number}/use-again",
        dependencies=_CHANGES,
        responses={
            404: _UNKNOWN,
            409: {"description": "It is not out of date and was not left out"},
        },
    )
    async def use_entry_again(number: PointId, how: PointReturn, by: By) -> Point:
        """Put a point to use that is out of date or was left out.

        Its `entries` are out of date then, unless both hold.
        """
        with refuse_with_reason():
            await memory.use_again(number, how.reason, both_hold=how.both_hold, by=by)
        return await one(number, by)

    @app.post(
        "/api/points/{number}/undo",
        dependencies=_CHANGES,
        responses={404: _UNKNOWN, 409: {"description": "Nothing can be taken back"}},
    )
    async def undo_decision(number: PointId, why: PointReason, by: By) -> Point:
        """Take back the newest decision on a point of a project or on a note.

        All points that it changed are as before. One that is offered again waits for a
        person.
        """
        with refuse_with_reason():
            await memory.undo(number, why.reason, by=by)
        return await one(number, by)


@contextmanager
def refuse_with_reason() -> Iterator[None]:
    try:
        yield
    except by_person.UnknownProjectError:
        raise unknown_project() from None
    except UnknownPointError:
        raise HTTPException(404, "There is no point with this number.") from None
    except by_person.PointRefusedError as error:
        raise HTTPException(409, str(error)) from None


def _question(one: questions.PointQuestion) -> PointQuestion:
    points = [
        OpenPoint(
            **point_fields(point.story),
            entries=[Point(**point_fields(entry)) for entry in point.entries],
        )
        for point in one.points
    ]
    return PointQuestion(
        project_id=one.project_id,
        project=one.project,
        thread_id=one.thread_id,
        thread=one.thread,
        question=one.question,
        instructions=one.instructions,
        points=points,
        since=one.since,
    )

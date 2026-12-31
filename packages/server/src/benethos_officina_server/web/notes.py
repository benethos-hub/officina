"""The requests for the notes of a coordinator."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI

from benethos_officina_common.points import NewNote, Point, PointReason
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.entries import refuse_with_reason
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.points import PointId, point_fields
from benethos_officina_server.web.projects import UNKNOWN_PROJECT

_CHANGES = [Depends(refuse_other_sites)]


def add_note_routes(
    app: FastAPI, stories: PointStories, memory: MemoryByPerson
) -> None:
    """Add the requests that list the notes, write one and take one back."""

    async def one(number: int, by: UUID) -> Point:
        return Point(**point_fields((await stories.one(number, by=by)).story))

    @app.get("/api/projects/{project_id}/notes", responses=UNKNOWN_PROJECT)
    async def list_notes(project_id: UUID) -> list[Point]:
        """List the notes in use of the coordinator, the one changed last first.

        They are points of the kind `note` at the level of the console. No other list of
        points has them.
        """
        with refuse_with_reason():
            notes = await stories.notes(project_id)
        return [Point(**point_fields(note)) for note in notes]

    @app.post(
        "/api/projects/{project_id}/notes",
        status_code=201,
        dependencies=_CHANGES,
        responses=UNKNOWN_PROJECT
        | {409: {"description": "There is no room for it, or the words are refused"}},
    )
    async def write_note(project_id: UUID, note: NewNote, by: By) -> Point:
        """Write a note. The next run of the coordinator finds it."""
        with refuse_with_reason():
            number = await memory.write_note(project_id, note.text, by=by)
        return await one(number, by)

    @app.post(
        "/api/points/{number}/take-back",
        dependencies=_CHANGES,
        responses={
            404: {"description": "Unknown point"},
            409: {"description": "It is no note, or it is not in use"},
        },
    )
    async def take_note_back(number: PointId, why: PointReason, by: By) -> Point:
        """Take back a note of a coordinator. It stays stored, and an undo brings it."""
        with refuse_with_reason():
            await memory.take_back(number, why.reason, by=by)
        return await one(number, by)

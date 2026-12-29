"""The requests for the notes of a coordinator."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from agent_xt_common import api
from agent_xt_common.texts import PlainName
from agent_xt_server.domain.console.notes import (
    Note,
    NoteRefusedError,
    Notes,
    UnknownNoteError,
)
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.web.origin import refuse_other_sites
from agent_xt_server.web.projects import UNKNOWN_PROJECT, unknown_project


def add_note_routes(app: FastAPI, notes: Notes) -> None:
    """Add the requests that read and change the notes."""

    @app.get("/api/projects/{project_id}/notes", responses=UNKNOWN_PROJECT)
    async def list_notes(project_id: UUID) -> list[api.Note]:
        """List the notes that the coordinator keeps, in the order of their names."""
        with _refuse():
            return [_sent(one) for one in await notes.every(project_id)]

    @app.put(
        "/api/projects/{project_id}/notes/{name}",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT | {409: {"description": "There is no room for it"}},
    )
    async def write_note(
        project_id: UUID, name: PlainName, note: api.NoteText
    ) -> api.Note:
        """Write a note, in place of one with the same name."""
        with _refuse():
            return _sent(await notes.write(project_id, name, note.text))

    @app.delete(
        "/api/projects/{project_id}/notes/{name}",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={404: {"description": "Unknown project or note"}},
    )
    async def remove_note(project_id: UUID, name: PlainName) -> None:
        with _refuse():
            await notes.remove(project_id, name)


def _sent(note: Note) -> api.Note:
    return api.Note(**asdict(note))


@contextmanager
def _refuse() -> Iterator[None]:
    """Refuse what cannot be done with the notes, with a reason."""
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownNoteError:
        raise HTTPException(404, "There is no note with this name.") from None
    except NoteRefusedError as error:
        raise HTTPException(409, str(error)) from None

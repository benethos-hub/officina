"""The requests for the files that go along with a text."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

from benethos_officina_common.api import FileTaken
from benethos_officina_common.messaging.files import kind_of
from benethos_officina_common.texts import FileName
from benethos_officina_server.domain.projects.files import (
    FileRefusedError,
    UnknownFileError,
)
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.files import (
    BYTES,
    COUNTED_BY_BODY_OF,
    body_of,
    handed_out,
)
from benethos_officina_server.web.origin import refuse_other_sites

_CHANGES = [Depends(refuse_other_sites)]
_UNKNOWN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown file"}}


def add_text_file_routes(app: FastAPI, waiting: WaitingFiles) -> None:
    """Add the requests that take such a file, hand it out and drop it."""

    @app.post(
        "/api/files/{name}",
        max_body_size=COUNTED_BY_BODY_OF,
        status_code=201,
        dependencies=_CHANGES,
        responses={
            409: {"description": "Too many files wait"},
            413: {"description": "The file is too large"},
        },
        openapi_extra={"requestBody": {"required": True, "content": BYTES}},
    )
    async def send_file(name: FileName, request: Request, by: By) -> FileTaken:
        """Keep the body as a file until a text names its id, for a day at most."""
        content = await body_of(request)
        with _said_to_a_person():
            file = await waiting.take(name, content, by=by)
        return FileTaken(id=file.id, name=name, kind=kind_of(name), size=file.size)

    @app.delete(
        "/api/files/{file_id}",
        status_code=204,
        dependencies=_CHANGES,
        responses=_UNKNOWN,
    )
    async def drop_file(file_id: UUID, by: By) -> None:
        """Remove a file that waits for its text. One that went along stays."""
        with _said_to_a_person():
            await waiting.drop(file_id, by=by)

    @app.get(
        "/api/files/{file_id}/content",
        response_class=StreamingResponse,
        responses=_UNKNOWN | {200: {"content": BYTES}},
    )
    async def load_file_of_text(file_id: UUID, by: By) -> StreamingResponse:
        """Hand a file out by its id, as a download. A picture says its kind.

        Until a text takes it along, its sender alone reads it. In a chat it is the user
        whose chat it is.
        """
        with _said_to_a_person():
            file = await waiting.one(file_id, by=by)
        return handed_out(file.name, file.size, waiting.content(file))


@contextmanager
def _said_to_a_person() -> Iterator[None]:
    try:
        yield
    except UnknownFileError:
        raise HTTPException(404, "There is no file with this id.") from None
    except FileRefusedError as error:
        raise HTTPException(409, str(error)) from None

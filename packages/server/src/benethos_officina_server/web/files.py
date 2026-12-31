"""The requests for the files of a project."""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated, Any, Final
from urllib.parse import quote
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from benethos_officina_common.lists import FilePage, FilesByGroup, FilesInPage
from benethos_officina_common.messaging.files import (
    MAX_FILE,
    FileGroup,
    FileSide,
    kind_of,
    parts_of,
)
from benethos_officina_common.projects import ProjectFile
from benethos_officina_common.states import FileOrder
from benethos_officina_common.texts import MAX_NUMBER, FileName, Name
from benethos_officina_server.domain.projects.file_lists import WantedFiles
from benethos_officina_server.domain.projects.files import (
    FileRefusedError,
    Files,
    UnknownFileError,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.web.answers import file_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.projects import UNKNOWN_PROJECT, unknown_project

PLAIN_BYTES = "application/octet-stream"
BYTES = {PLAIN_BYTES: {"schema": {"type": "string", "format": "binary"}}}
# A page can show a file of these kinds as a picture. A script in an SVG does not run
# there.
_PICTURES = frozenset(
    {"image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"}
)
UNKNOWN_FILE: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project or file"}
}
_ON_DISK: dict[int | str, dict[str, Any]] = {
    409: {"description": "The files lie on a disk of the workers"}
}
# An agent can have written the file, so it can hold a script. No browser runs it as
# a page of this server.
AS_DOWNLOAD = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "sandbox; default-src 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
}
# ``body_of`` counts what comes and says how large a file may be.
COUNTED_BY_BODY_OF: Final = sys.maxsize

Version = Annotated[int | None, Query(ge=1, le=MAX_NUMBER)]


@dataclass(frozen=True)
class FileFilters:
    """Which files a page holds, and in which order."""

    text: Annotated[Name, Query()] = ""
    group: FileGroup | None = None
    order: FileOrder = FileOrder.NEWEST
    skip: Annotated[int, Query(ge=0)] = 0
    most: FilesInPage = 20


def add_file_routes(app: FastAPI, files: Files) -> None:
    """Add the requests that list files, take them in, hand them out and remove them."""

    @app.get("/api/projects/{project_id}/files", responses=UNKNOWN_PROJECT)
    async def list_files(project_id: UUID) -> list[ProjectFile]:
        """List the newest version of each file, in the order of the names."""
        with said_to_a_person():
            return [file_sent(one) for one in await files.of_project(project_id)]

    @app.get("/api/projects/{project_id}/attachments", responses=UNKNOWN_PROJECT)
    async def page_attachments(
        project_id: UUID, filters: Annotated[FileFilters, Depends()]
    ) -> FilePage:
        """List attachments of a project, each one in its newest version.

        `text` holds words, and each of them stands in the name. `skip` says how many
        files to pass over.
        """
        return await _page(files, project_id, FileSide.ATTACHMENTS, filters)

    @app.get("/api/projects/{project_id}/results", responses=UNKNOWN_PROJECT)
    async def page_results(
        project_id: UUID, filters: Annotated[FileFilters, Depends()]
    ) -> FilePage:
        """List results of a project, each one in its newest version.

        `text` holds words. Each of them stands in the name, or in the title of the
        thread that saved this version. `skip` says how many files to pass over.
        """
        return await _page(files, project_id, FileSide.RESULTS, filters)

    @app.post(
        "/api/projects/{project_id}/files/{name}",
        max_body_size=COUNTED_BY_BODY_OF,
        status_code=201,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown project, or no result has this name"},
            409: {
                "description": "The name belongs to the other side, the files are too"
                " large together, or they lie on a disk of the workers"
            },
            413: {"description": "The file is too large"},
        },
        openapi_extra={"requestBody": {"required": True, "content": BYTES}},
    )
    async def save_file(
        project_id: UUID,
        name: FileName,
        request: Request,
        by: By,
        belongs_to: FileSide = FileSide.ATTACHMENTS,
    ) -> ProjectFile:
        """Save the body as a file. A name that exists gets a new version.

        `belongs_to` says where the person means to save it. A new file is an
        attachment. A result can only get a new version.
        """
        content = await body_of(request)
        with said_to_a_person():
            return file_sent(
                await files.save(project_id, name, content, belongs_to, by=by)
            )

    @app.get("/api/projects/{project_id}/files/{name}", responses=UNKNOWN_FILE)
    async def list_versions(project_id: UUID, name: FileName) -> list[ProjectFile]:
        """List the versions of a file, the newest first."""
        with said_to_a_person():
            return [file_sent(one) for one in await files.versions(project_id, name)]

    @app.get(
        "/api/projects/{project_id}/files/{name}/content",
        response_class=StreamingResponse,
        responses=UNKNOWN_FILE | _ON_DISK | {200: {"content": BYTES}},
    )
    async def load_file(
        project_id: UUID, name: FileName, version: Version = None
    ) -> StreamingResponse:
        """Hand a file out as a download. Without a version it is the newest.

        A picture comes with its media type, so that a page can show it. Any other file
        comes as plain bytes.
        """
        with said_to_a_person():
            file = await files.find(project_id, name, version)
            first = await files.part(file, 1)

        async def parts() -> AsyncIterator[bytes]:
            yield first
            for number in range(2, parts_of(file.size) + 1):
                yield await files.part(file, number)

        return handed_out(file.name, file.size, parts())

    @app.delete(
        "/api/projects/{project_id}/files/{name}",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_FILE,
    )
    async def remove_file(project_id: UUID, name: FileName, by: By) -> None:
        """Remove a file with all its versions.

        It can be brought back for 30 days.
        """
        with said_to_a_person():
            await files.remove(project_id, name, by=by)


def handed_out(
    name: str, size: int, content: AsyncIterator[bytes], kind: str | None = None
) -> StreamingResponse:
    """Return a file as a download. A picture says its kind, and what names one."""
    # A file of a repository can have a name that a header has to encode.
    encoded = quote(name, safe="")
    named = f'filename="{name}"' if encoded == name else f"filename*=UTF-8''{encoded}"
    told = {
        "Content-Disposition": f"attachment; {named}",
        "Content-Length": str(size),
    }
    if kind is None:
        kind = kind_of(name) if kind_of(name) in _PICTURES else PLAIN_BYTES
    return StreamingResponse(
        content,
        media_type=kind,
        headers=AS_DOWNLOAD | told,
    )


async def _page(
    files: Files, project_id: UUID, side: FileSide, filters: FileFilters
) -> FilePage:
    wanted = WantedFiles(text=filters.text, group=filters.group, order=filters.order)
    with said_to_a_person():
        page = await files.page(
            project_id, side, wanted, skip=filters.skip, most=filters.most
        )
    return FilePage(
        files=[file_sent(one) for one in page.files],
        more=page.more,
        total=page.total,
        by_group=FilesByGroup(**{one.value: page.by_group[one] for one in FileGroup}),
    )


async def body_of(request: Request) -> bytes:
    """Return the body of a request that is not larger than a file may be."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > MAX_FILE:
            most = MAX_FILE // 1_000_000
            raise HTTPException(413, f"A file has at most {most} megabytes.")
    return bytes(content)


@contextmanager
def said_to_a_person() -> Iterator[None]:
    """Turn what the files of a project raise into an answer."""
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownFileError:
        raise HTTPException(404, "The project has no such file.") from None
    except FileRefusedError as error:
        raise HTTPException(409, str(error)) from None

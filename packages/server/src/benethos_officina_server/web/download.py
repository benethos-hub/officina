"""The requests that hand out a project, or its results, as one archive."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.projects.download import (
    files_to_pack,
    pack,
    pack_results,
    settings_of,
)
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.histories import Histories
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.web.answers import event_sent, project_sent
from benethos_officina_server.web.files import AS_DOWNLOAD
from benethos_officina_server.web.packs import BYTES_OF_ZIP, ZIP, add_pack_routes
from benethos_officina_server.web.refusals import UNKNOWN_PROJECT, refuse_project_files

_ARCHIVE: dict[int | str, dict[str, Any]] = UNKNOWN_PROJECT | {
    200: {"content": BYTES_OF_ZIP}
}
_ON_DISK: dict[int | str, dict[str, Any]] = {
    409: {"description": "The files lie on a disk of the workers"}
}


def add_download_routes(
    app: FastAPI,
    projects: Projects,
    files: Files,
    packs: RepositoryPacks,
    memory: MemoryWrittenOut,
    histories: Histories,
    every_file: EveryFile,
) -> None:
    """Add the requests that pack a project, and those for its repository."""
    add_pack_routes(app, projects, packs)

    @app.get(
        "/api/projects/{project_id}/download",
        response_class=StreamingResponse,
        responses=_ARCHIVE,
    )
    async def download_project(project_id: UUID) -> StreamingResponse:
        """Hand out a project as a ZIP archive.

        It holds the newest version of each file, in the folders `attachments` and
        `results`, and the earlier ones in `older-versions`. A file that was removed is
        in `removed` as long as it can be brought back. `files.md` lists every version.
        Files on a disk of the workers are listed there and are not in the archive.

        `project.md` holds the description, the links, the names of the folders and the
        instructions. `project.json` holds every setting, and no credential.
        `changes.md` tells what persons did with the project itself. The folder
        `repository` holds the files of the repository when a pack of it is ready, and
        `project.md` says so. The folder `memory` holds each point of the memory with
        everything that was done with it.

        The folders `threads`, `console` and `upkeep` hold what happened there. Each run
        has its steps in words and a file with every event. What has the form of a
        password, a token or a key is struck in the histories and in what is said about
        the project.

        The archive is packed while it is sent, so no header says how large it is.
        """
        with refuse_project_files():
            project = await projects.one(project_id)
            chosen = await every_file.of_project(project)
            repository = await packs.ready(project_id)
            parts = (
                chosen.told,
                settings_of(project, project_sent(project).model_dump(mode="json")),
                await memory.of_project(project_id),
                await histories.of_project(project, event_sent),
            )
        archive = pack(project, chosen.placed, files, packs, repository, parts)
        return _sent(project.name, archive)

    @app.get(
        "/api/projects/{project_id}/results/download",
        response_class=StreamingResponse,
        responses=_ARCHIVE | _ON_DISK,
    )
    async def download_results(project_id: UUID) -> StreamingResponse:
        """Hand out the results of a project as a ZIP archive.

        It holds the newest version of each one in the folder `results`. Without results
        it is empty. It is packed while it is sent, so no header says how large it is.
        """
        with refuse_project_files():
            project = await projects.one(project_id)
            chosen = await files_to_pack(project, files)
        return _sent(f"{project.name}-results", pack_results(chosen, files))


def _sent(name: str, archive: AsyncIterator[bytes]) -> StreamingResponse:
    # The name of a project is a plain word.
    named = {"Content-Disposition": f'attachment; filename="{name}.zip"'}
    return StreamingResponse(archive, media_type=ZIP, headers=AS_DOWNLOAD | named)

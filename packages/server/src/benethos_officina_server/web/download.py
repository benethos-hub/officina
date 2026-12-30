"""The request that hands out a project as one archive."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from benethos_officina_server.domain.projects.download import files_to_pack, pack
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.web.files import AS_DOWNLOAD, said_to_a_person
from benethos_officina_server.web.projects import UNKNOWN_PROJECT

_ZIP = "application/zip"
_BYTES = {_ZIP: {"schema": {"type": "string", "format": "binary"}}}


def add_download_routes(app: FastAPI, projects: Projects, files: Files) -> None:
    """Add the request that packs a project."""

    @app.get(
        "/api/projects/{project_id}/download",
        response_class=StreamingResponse,
        responses=UNKNOWN_PROJECT
        | {
            200: {"content": _BYTES},
            409: {"description": "The files lie on a disk of the workers"},
        },
    )
    async def download_project(project_id: UUID) -> StreamingResponse:
        """Hand out a project as a ZIP archive.

        It holds the newest version of each file, in the folders `attachments` and
        `results`. `project.md` holds the description, the links, the names of the
        folders and the instructions. The repository and the memory are not in it.

        The archive is packed while it is sent, so no header says how large it is.
        """
        with said_to_a_person():
            project = await projects.one(project_id)
            chosen = await files_to_pack(project, files)
        # The name of a project is a plain word.
        name = {"Content-Disposition": f'attachment; filename="{project.name}.zip"'}
        return StreamingResponse(
            pack(project, chosen, files), media_type=_ZIP, headers=AS_DOWNLOAD | name
        )

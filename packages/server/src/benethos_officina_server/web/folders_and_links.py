"""The requests for the folders and the links of a project."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_common.projects import ProjectFolder
from benethos_officina_server.domain.projects.folders_and_links import (
    FoldersAndLinks,
    LinkFields,
    NameRefusedError,
    UnknownNameError,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.projects import UNKNOWN_PROJECT, unknown_project

_CHANGES = [Depends(refuse_other_sites)]
_FULL: dict[int | str, dict[str, Any]] = {
    409: {"description": "The name is taken, or the project has the most it can have"}
}
_UNKNOWN_FOLDER: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project or folder"}
}
_UNKNOWN_LINK: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project or link"}
}


def add_folder_and_link_routes(app: FastAPI, both: FoldersAndLinks) -> None:
    """Add the requests that change one folder or one link. The project lists them."""

    @app.post(
        "/api/projects/{project_id}/folders",
        status_code=201,
        dependencies=_CHANGES,
        responses=UNKNOWN_PROJECT | _FULL,
    )
    async def add_folder(
        project_id: UUID, folder: ProjectFolder, by: By
    ) -> ProjectFolder:
        """Name one more folder at the workers that the agents read."""
        with _said_to_a_person():
            await both.add_folder(project_id, folder.name, by=by)
        return folder

    @app.delete(
        "/api/projects/{project_id}/folders/{name}",
        status_code=204,
        dependencies=_CHANGES,
        responses=_UNKNOWN_FOLDER,
    )
    async def remove_folder(project_id: UUID, name: str, by: By) -> None:
        """Take a folder away from the agents. It stays at the workers."""
        with _said_to_a_person():
            await both.remove_folder(project_id, name, by=by)

    @app.post(
        "/api/projects/{project_id}/links",
        status_code=201,
        dependencies=_CHANGES,
        responses=UNKNOWN_PROJECT | _FULL,
    )
    async def add_link(project_id: UUID, link: ProjectLink, by: By) -> ProjectLink:
        """Name one more page that the agents read."""
        with _said_to_a_person():
            await both.add_link(project_id, _fields_of(link), by=by)
        return link

    @app.put(
        "/api/projects/{project_id}/links/{name}",
        dependencies=_CHANGES,
        responses=_UNKNOWN_LINK | _FULL,
    )
    async def change_link(
        project_id: UUID, name: str, link: ProjectLink, by: By
    ) -> ProjectLink:
        """Change a link. Its name can be a new one, and it keeps its place."""
        with _said_to_a_person():
            await both.change_link(project_id, name, _fields_of(link), by=by)
        return link

    @app.delete(
        "/api/projects/{project_id}/links/{name}",
        status_code=204,
        dependencies=_CHANGES,
        responses=_UNKNOWN_LINK,
    )
    async def remove_link(project_id: UUID, name: str, by: By) -> None:
        with _said_to_a_person():
            await both.remove_link(project_id, name, by=by)


def _fields_of(link: ProjectLink) -> LinkFields:
    return LinkFields(name=link.name, address=link.address, inside=link.inside)


@contextmanager
def _said_to_a_person() -> Iterator[None]:
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownNameError as error:
        raise HTTPException(404, str(error)) from None
    except NameRefusedError as error:
        raise HTTPException(409, str(error)) from None

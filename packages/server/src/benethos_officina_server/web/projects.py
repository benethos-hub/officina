"""The requests for the projects."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.projects import (
    NewProject,
    Project,
    ProjectChange,
    ProjectReturn,
)
from benethos_officina_server.domain.projects.projects import (
    FilesStayError,
    NameTakenError,
    PinnedAlreadyError,
    ProjectAtWorkError,
    ProjectFields,
    Projects,
    RemoteRefusedError,
    UnknownProjectError,
)
from benethos_officina_server.web.actions import refuse_unknown_type
from benethos_officina_server.web.answers import project_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites

UNKNOWN_PROJECT: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project"}
}


def add_project_routes(app: FastAPI, projects: Projects) -> None:
    """Add the requests that read and change projects."""

    @app.get("/api/projects")
    async def list_projects(archived: bool = False) -> list[Project]:
        """List the projects. With `archived` those in the archive are among them."""
        return [project_sent(one) for one in await projects.every(archived=archived)]

    @app.post(
        "/api/projects",
        status_code=201,
        dependencies=[Depends(refuse_other_sites)],
        responses={409: {"description": "The name is taken"}},
    )
    async def enter_project(new: NewProject, by: By) -> Project:
        try:
            with refuse_unknown_type(), _refuse_remote():
                return project_sent(await projects.enter(**new.model_dump(), by=by))
        except NameTakenError:
            raise HTTPException(409, "Another project has this name.") from None

    @app.get("/api/projects/{project_id}", responses=UNKNOWN_PROJECT)
    async def read_project(project_id: UUID) -> Project:
        try:
            return project_sent(await projects.one(project_id))
        except UnknownProjectError:
            raise unknown_project() from None

    @app.patch(
        "/api/projects/{project_id}",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT
        | {409: {"description": "It has files already, or more entries are pinned"}},
    )
    async def change_project(
        project_id: UUID, change: ProjectChange, by: By
    ) -> Project:
        """Change a project. A field that is left out stays as it is."""
        # A field goes in whole, also with what a part of it leaves out.
        fields = cast(ProjectFields, change.model_dump(include=change.model_fields_set))
        try:
            with refuse_unknown_type(), _refuse_remote():
                return project_sent(await projects.change(project_id, **fields, by=by))
        except UnknownProjectError:
            raise unknown_project() from None
        except PinnedAlreadyError as error:
            raise HTTPException(409, str(error)) from None
        except FilesStayError:
            raise HTTPException(
                409,
                "The project has files already. Removed ones count as long as they are"
                " kept. Delete all of them for good before its files lie at another"
                " place.",
            ) from None


def add_archive_routes(app: FastAPI, projects: Projects) -> None:
    """Add the requests that put a project into the archive and take it back."""

    @app.post(
        "/api/projects/{project_id}/archive",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT | {409: {"description": "Something is still open"}},
    )
    async def archive_project(project_id: UUID, by: By) -> Project:
        """Archive a project. All of it can still be read, and it takes no task.

        Its name is free for another project.
        """
        try:
            return project_sent(await projects.archive(project_id, by=by))
        except UnknownProjectError:
            raise unknown_project() from None
        except ProjectAtWorkError as error:
            raise HTTPException(409, str(error)) from None

    @app.post(
        "/api/projects/{project_id}/take-back",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT | {409: {"description": "The name is taken"}},
    )
    async def take_project_back(
        project_id: UUID, by: By, back: ProjectReturn | None = None
    ) -> Project:
        """Take a project out of the archive.

        It needs another name when a project has its own by now.
        """
        name = None if back is None else back.name
        try:
            return project_sent(await projects.take_back(project_id, name, by=by))
        except UnknownProjectError:
            raise unknown_project() from None
        except NameTakenError:
            raise HTTPException(409, "Another project has this name.") from None


@contextmanager
def _refuse_remote() -> Iterator[None]:
    try:
        yield
    except RemoteRefusedError as error:
        raise HTTPException(422, str(error)) from None


def unknown_project() -> HTTPException:
    return HTTPException(404, "There is no project with this id.")

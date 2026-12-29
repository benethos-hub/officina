"""The requests for the projects."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from agent_xt_common.api import NewProject, Project, ProjectChange
from agent_xt_server.domain.projects.projects import (
    NameTakenError,
    ProjectFields,
    Projects,
    RemoteRefusedError,
    UnknownProjectError,
)
from agent_xt_server.web.actions import refuse_unknown_type
from agent_xt_server.web.answers import project_sent
from agent_xt_server.web.origin import refuse_other_sites

UNKNOWN_PROJECT: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project"}
}


def add_project_routes(app: FastAPI, projects: Projects) -> None:
    """Add the requests that read and change projects."""

    @app.get("/api/projects")
    async def list_projects() -> list[Project]:
        return [project_sent(one) for one in await projects.every()]

    @app.post(
        "/api/projects",
        status_code=201,
        dependencies=[Depends(refuse_other_sites)],
        responses={409: {"description": "The name is taken"}},
    )
    async def enter_project(new: NewProject) -> Project:
        try:
            with refuse_unknown_type(), _refuse_remote():
                return project_sent(await projects.enter(**new.model_dump()))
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
        responses=UNKNOWN_PROJECT,
    )
    async def change_project(project_id: UUID, change: ProjectChange) -> Project:
        """Change a project. A field that is left out stays as it is."""
        fields = cast(ProjectFields, change.model_dump(exclude_unset=True))
        try:
            with refuse_unknown_type(), _refuse_remote():
                return project_sent(await projects.change(project_id, **fields))
        except UnknownProjectError:
            raise unknown_project() from None


@contextmanager
def _refuse_remote() -> Iterator[None]:
    try:
        yield
    except RemoteRefusedError as error:
        raise HTTPException(422, str(error)) from None


def unknown_project() -> HTTPException:
    return HTTPException(404, "There is no project with this id.")

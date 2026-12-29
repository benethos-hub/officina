"""Enter a project, read the projects and change one."""

from __future__ import annotations

from typing import TypedDict, Unpack
from uuid import UUID, uuid4

from agent_xt_common.messaging.console import Mode
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.shared.records import NewProject, Project

# The layers above take this from here and not from the data.
__all__ = [
    "NameTakenError",
    "Project",
    "ProjectFields",
    "Projects",
    "UnknownProjectError",
]


class UnknownProjectError(Exception):
    """There is no project with this id."""


class NameTakenError(Exception):
    """Another project has this name."""


class ProjectFields(TypedDict, total=False):
    """What changes in a project. A field that is missing stays."""

    description: str
    instructions: str
    start_branch: str | None
    lasting_branches: bool
    coordinator: str | None
    coordinator_model: str | None
    notices: bool
    threads_at_work: int
    papers: tuple[str, ...]
    results: Mode
    questions: Mode


class Projects:
    """What a person does with the projects."""

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def enter(
        self, name: str, repository: str | None = None, **fields: Unpack[ProjectFields]
    ) -> Project:
        """Store a project. Raise ``NameTakenError`` when its name is not free."""
        new = NewProject(id=uuid4(), name=name, repository=repository, **fields)
        async with self._database.transaction() as data:
            if not await data.projects.add(new):
                raise NameTakenError(name)
            project = _known(await data.projects.one(new.id), new.id)
        self._live.put(Change("project", project_id=project.id))
        return project

    async def every(self) -> list[Project]:
        """Return every project in the order of their names."""
        async with self._database.transaction() as data:
            return await data.projects.every()

    async def one(self, project_id: UUID) -> Project:
        """Return one project or raise ``UnknownProjectError``."""
        async with self._database.transaction() as data:
            return _known(await data.projects.one(project_id), project_id)

    async def change(
        self, project_id: UUID, **fields: Unpack[ProjectFields]
    ) -> Project:
        """Change a project. Raise ``UnknownProjectError`` when there is none.

        What was handed to an agent before stays as it was.
        """
        async with self._database.transaction() as data:
            if fields:
                await data.projects.change(project_id, dict(fields))
            project = _known(await data.projects.one(project_id), project_id)
        self._live.put(Change("project", project_id=project.id))
        return project


def _known(project: Project | None, project_id: UUID) -> Project:
    if project is None:
        raise UnknownProjectError(str(project_id))
    return project

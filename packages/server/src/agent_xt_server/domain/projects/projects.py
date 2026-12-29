"""Enter a project, read the projects and change one."""

from __future__ import annotations

from typing import TypedDict, Unpack
from uuid import UUID, uuid4

from agent_xt_common.messaging.console import Mode
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.projects.console import new_console
from agent_xt_server.domain.runs.first_agents import coordinator_of
from agent_xt_server.domain.runs.line import begin_waiting, tell_others
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.domain.tasks import Tasks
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

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def enter(
        self, name: str, repository: str | None = None, **fields: Unpack[ProjectFields]
    ) -> Project:
        """Store a project with its console.

        Raise ``NameTakenError`` when its name is not free, and ``UnknownTypeError``
        when it names an unknown type for its coordinator.
        """
        new = NewProject(id=uuid4(), name=name, repository=repository, **fields)
        async with self._database.transaction() as data:
            if not await data.projects.add(new):
                raise NameTakenError(name)
            await data.threads.add(new_console(new.id))
            project = self._usable(await data.projects.one(new.id), new.id)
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

        Raise ``UnknownTypeError`` when it names an unknown type for its coordinator.
        What was handed to an agent before stays as it was.
        """
        async with self._database.transaction() as data:
            await data.projects.lock(project_id)
            if fields:
                await data.projects.change(project_id, dict(fields))
            project = self._usable(await data.projects.one(project_id), project_id)
            # More of its threads can work side by side now.
            begun = await begin_waiting(data, project_id)
        await tell_others(begun, self._tasks, self._live)
        self._live.put(Change("project", project_id=project.id))
        return project

    def _usable(self, project: Project | None, project_id: UUID) -> Project:
        """Return a project whose coordinator can work. A wrong one is not stored."""
        found = _known(project, project_id)
        if found.coordinator is not None:
            coordinator_of(self._catalog, found)
        return found


def _known(project: Project | None, project_id: UUID) -> Project:
    if project is None:
        raise UnknownProjectError(str(project_id))
    return project

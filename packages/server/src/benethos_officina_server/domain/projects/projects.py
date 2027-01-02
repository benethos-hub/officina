"""Enter a project, read the projects and change one."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from typing import TypedDict, Unpack
from uuid import UUID, uuid4

from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.messaging.console import MemoryMode, Mode
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.states import (
    ProjectAct,
    RunPurpose,
    RunState,
)
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.errors import UnknownProjectError
from benethos_officina_server.domain.points.offering import hand_over
from benethos_officina_server.domain.points.pins import characters, pinned_in
from benethos_officina_server.domain.projects.console import new_console
from benethos_officina_server.domain.rights import UserGoneError
from benethos_officina_server.domain.runs.first_agents import coordinator_of
from benethos_officina_server.domain.runs.line import (
    begin_waiting,
    pass_on,
    tell_others,
)
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.results import on_their_way
from benethos_officina_server.domain.runs.runs import stop_run
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.projects import LinkFields, NewProject, Project
from benethos_officina_server.shared.runs import Run

# The layers above take this from here and not from the data.
__all__ = [
    "NameTakenError",
    "Project",
    "ProjectAtWorkError",
    "ProjectFields",
    "Projects",
    "RemoteRefusedError",
    "UnknownProjectError",
]


class NameTakenError(Exception):
    """The owner of a project has another one with this name."""


class ProjectAtWorkError(Exception):
    """A project cannot be archived. The text says what is open."""


class RemoteRefusedError(Exception):
    """A project cannot have this remote or name what runs there. The text says why."""


class PinnedAlreadyError(Exception):
    """The pinned entries of a project have more characters than they may have."""

    def __init__(self, count: int) -> None:
        super().__init__(
            f"The pinned entries have {count} characters. Take the pin off some first."
        )


class ProjectFields(TypedDict, total=False):
    """What changes in a project. A field that is missing stays."""

    description: str
    instructions: str
    start_branch: str | None
    remote: str | None
    git_server: GitServer | None
    lasting_branches: bool
    coordinator: str | None
    coordinator_model: str | None
    notices: bool
    threads_at_work: int
    papers: tuple[str, ...]
    results: Mode
    questions: Mode
    memory: MemoryMode
    pinned_size: int
    thread_points_size: int
    directory_size: int
    archive_size: int
    skills: AllowedSkills


class NewProjectFields(ProjectFields, total=False):
    """What a person says of a new project. Its links change one by one."""

    links: tuple[LinkFields, ...]


class Projects:
    """What a person does with the projects. ``by`` is the user who does it.

    ``without_tls`` names the hosts whose remotes can be reached over plain HTTP, each
    with its port.
    """

    def __init__(
        self,
        database: Database,
        live: Live,
        tasks: Tasks,
        catalog: Catalog,
        without_tls: Collection[str] = (),
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog
        self._without_tls = frozenset(without_tls)

    async def enter(
        self,
        name: str,
        *,
        by: UUID,
        makes_repository: bool = False,
        **fields: Unpack[NewProjectFields],
    ) -> Project:
        """Store a project with its console.

        With ``makes_repository`` it gets an empty repository, and with a remote a
        clone of it. A worker makes either one. Raise ``NameTakenError`` when the user
        has a project with its name, ``UnknownTypeError`` when it names an unknown type
        for its coordinator, ``RemoteRefusedError``, and ``UserGoneError``.
        """
        new = new_project(name, by=by, makes_repository=makes_repository, **fields)
        self._refuse_unusable(new)
        async with self._database.transaction() as data:
            await add_project(data, new)
            project = _known(await data.projects.one(new.id), new.id)
        self._live.put(Change("project", project_id=project.id))
        return project

    async def every(self, *, by: UUID, archived: bool = False) -> list[Project]:
        """Return the projects that a user reads, in the order of their names.

        ``archived`` says whether those in the archive are among them.
        """
        async with self._database.transaction() as data:
            return await data.projects.every(by=by, archived=archived)

    async def archive(self, project_id: UUID, *, by: UUID) -> Project:
        """Put a project into the archive. Everything in it stays and can be read.

        One that is there already stays as it is. Raise ``UnknownProjectError``, or
        ``ProjectAtWorkError`` when something in it works or waits. A run that writes
        the directory of its memory does not count. It is stopped.
        """
        stopped = []
        async with self._database.transaction() as data:
            # No run is entered until this is done.
            project = _known(await data.projects.lock(project_id), project_id)
            if project.archived_at is None:
                if open_yet := await _open_in(data, project_id):
                    raise ProjectAtWorkError(open_yet)
                await data.projects.archive(project_id)
                await data.project_steps.add(project_id, ProjectAct.ARCHIVED, by)
                # The project is in the archive first, so no further run is entered. The
                # server stops this one, and no user.
                for one in await _upkeep_of(data, project_id):
                    effect = await stop_run(data, self._catalog, one)
                    stopped.append((one.id, effect))
            project = _known(await data.projects.one(project_id), project_id)
        for run_id, effect in stopped:
            await pass_on(effect, run_id, self._tasks, self._live)
        self._live.put(Change("project", project_id=project.id))
        return project

    async def take_back(
        self, project_id: UUID, name: str | None = None, *, by: UUID
    ) -> Project:
        """Take a project out of the archive, under another name when one is given.

        One that is not there stays as it is. Raise ``UnknownProjectError``, or
        ``NameTakenError`` when its owner has another project with the name.
        """
        async with self._database.transaction() as data:
            project = _known(await data.projects.lock(project_id), project_id)
            if project.archived_at is not None:
                name = name or project.name
                if not await data.projects.take_back(project_id, name):
                    raise NameTakenError(name)
                other = (name,) if name != project.name else ()
                await data.project_steps.add(
                    project_id, ProjectAct.TAKEN_BACK, by, *other
                )
            project = _known(await data.projects.one(project_id), project_id)
        self._live.put(Change("project", project_id=project.id))
        return project

    async def one(self, project_id: UUID) -> Project:
        """Return one project or raise ``UnknownProjectError``."""
        async with self._database.transaction() as data:
            return _known(await data.projects.one(project_id), project_id)

    async def change(
        self,
        project_id: UUID,
        *,
        by: UUID,
        **fields: Unpack[ProjectFields],
    ) -> Project:
        """Change a project. Raise ``UnknownProjectError`` when there is none.

        Raise ``UnknownTypeError`` when it names an unknown type for its coordinator,
        ``RemoteRefusedError``, ``FilesStayError`` when it has files and they are to lie
        elsewhere, and ``PinnedAlreadyError`` when its pinned entries would not fit.
        What was handed to an agent before stays as it was. A project whose remote
        changes loses the credential for it. It loses the product that runs there too,
        unless one is given with the change.
        """
        async with self._database.transaction() as data:
            before = _known(await data.projects.lock(project_id), project_id)
            if fields.get("remote", before.remote) != before.remote:
                if fields.get("remote") is None:
                    # A new thread would start at the state of the first clone.
                    raise RemoteRefusedError(
                        "The remote of a project cannot be taken away. It can be"
                        " changed."
                    )
                # It was given for the other address and must not reach a new one.
                await data.credentials.remove(project_id)
                # A wrong product takes a push and says nothing of it.
                fields.setdefault("git_server", None)
            self._refuse_unusable(replace(before, **fields))
            if "pinned_size" in fields:
                pinned = await pinned_in(data, project_id)
                if (count := await characters(data, pinned)) > fields["pinned_size"]:
                    raise PinnedAlreadyError(count)
            if fields:
                await data.projects.change(project_id, dict(fields))
            decides = fields.get("memory", before.memory)
            other_decides = decides != before.memory
            if other_decides:
                await hand_over(
                    data, project_id, to_person=decides == MemoryMode.MANUAL
                )
            project = _known(await data.projects.one(project_id), project_id)
            await _keep_change(data, before, project, fields, by)
            # More of its threads can work side by side now.
            begun = await begin_waiting(data, project_id)
        await tell_others(begun, self._tasks, self._live)
        self._live.put(Change("project", project_id=project.id))
        if other_decides:
            self._live.put(Change("memory", project_id=project.id))
        return project

    def _refuse_unusable(self, project: NewProject) -> None:
        """Refuse a project that nobody can work with, before it is stored."""
        if project.coordinator is not None:
            coordinator_of(self._catalog, project)
        refuse_remote(project, self._without_tls)


def refuse_remote(project: NewProject, without_tls: Collection[str]) -> None:
    """Refuse a remote that the project cannot have, or raise nothing.

    ``without_tls`` names the hosts that can be reached over plain HTTP, each with its
    port.
    """
    address = project.remote
    if address is None:
        if project.git_server is not None:
            raise RemoteRefusedError(
                "Only a project with a remote names what runs there."
            )
        return
    if project.makes_repository:
        raise RemoteRefusedError(
            "A repository that the system began empty has no remote."
        )
    if project.repository is None:
        raise RemoteRefusedError("A project gets its remote when it is entered.")
    scheme, _, rest = address.partition("://")
    if scheme != "https" and rest.partition("/")[0] not in without_tls:
        raise RemoteRefusedError(
            "The address of a remote begins with https://. The server names no"
            " other host that is reached without it."
        )


def new_project(
    name: str,
    *,
    by: UUID,
    makes_repository: bool = False,
    **fields: Unpack[NewProjectFields],
) -> NewProject:
    """Make a project that is not stored yet. Nobody looks at the fields.

    ``by`` is the user who enters it and owns it from then on.
    """
    project_id = uuid4()
    repository = None
    if makes_repository or fields.get("remote") is not None:
        # No other project ever has this name.
        repository = f"{name}_{project_id}"
    return NewProject(
        id=project_id,
        owner_id=by,
        name=name,
        repository=repository,
        makes_repository=makes_repository,
        **fields,
    )


async def add_project(data: Transaction, new: NewProject) -> None:
    """Store a project with its console.

    Raise ``NameTakenError`` when its owner has one with its name, and
    ``UserGoneError``.
    """
    # Whoever enters it can be removed at the same moment.
    if not await data.users.hold(new.owner_id):
        raise UserGoneError
    if not await data.projects.add(new):
        raise NameTakenError(new.name)
    await data.threads.add(new_console(new.id))
    await data.project_steps.add(new.id, ProjectAct.ENTERED, new.owner_id)


async def _keep_change(
    data: Transaction,
    before: Project,
    after: Project,
    fields: Collection[str],
    by: UUID,
) -> None:
    """Keep which fields of a project have another value now, if any has."""
    names = [one for one in fields if getattr(before, one) != getattr(after, one)]
    if names:
        await data.project_steps.add(after.id, ProjectAct.CHANGED, by, *names)


async def _open_in(data: Transaction, project_id: UUID) -> str | None:
    """Say what works or waits in a project, or return ``None``."""
    # Nobody asked for the upkeep, and no list shows it.
    upkeep = {one.id for one in await _upkeep_of(data, project_id)}
    unfinished = await data.runs.unfinished(project_id)
    others = [one for one in unfinished if one.id not in upkeep]
    in_line = sum(one.state == RunState.WAITING for one in others)
    counts = {
        "Runs at work": len(others) - in_line,
        "Runs waiting in a line": in_line,
        "Questions and commands for a person": len(
            await data.waiting.every(project_id, by=None)
        ),
        "Results that are on their way": len(await on_their_way(data, project_id)),
    }
    parts = [f"{what}: {number}." for what, number in counts.items() if number]
    return " ".join(["The project has open work.", *parts]) if parts else None


async def _upkeep_of(data: Transaction, project_id: UUID) -> list[Run]:
    """Return the run that writes the directory of the memory, when one is entered."""
    unfinished = await data.runs.unfinished(project_id)
    return [one for one in unfinished if one.purpose == RunPurpose.DIRECTORY]


def _known(project: Project | None, project_id: UUID) -> Project:
    if project is None:
        raise UnknownProjectError(str(project_id))
    return project

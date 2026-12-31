"""Say how the server stands and what no worker can do. Keep the settings for all."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.signs import Below, WorkerSign
from benethos_officina_common.states import Ability, FilePlace
from benethos_officina_common.system import ProjectDefaults
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.revisions import newest_revision
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.workers import KnownWorker, Workers
from benethos_officina_server.shared.records import Project
from benethos_officina_server.shared.settings_for_all import SettingsForAll

# The layers above take this from here.
__all__ = ["KnownWorker", "Lack", "SettingsForAll", "Standing", "System"]


class Queue(Protocol):
    """What keeps the tasks for the workers."""

    async def load(self) -> tuple[int, int] | None:
        """Return how many tasks wait for a worker and how many are at work.

        Return ``None`` when it does not answer.
        """
        ...


@dataclass(frozen=True)
class _Need:
    ability: Ability
    name: str | None = None
    # A repository that a worker makes when it is missing.
    is_made: bool = False


@dataclass(frozen=True)
class Lack:
    """Something that no worker can do, and who needs it."""

    ability: Ability
    name: str | None
    types: list[str] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class Standing:
    """How the server stands at one moment."""

    started_at: datetime
    revision: str | None
    newest_revision: str
    # Tasks that wait and tasks at work. Missing when NATS does not answer.
    load: tuple[int, int] | None
    workers: list[KnownWorker]
    # Missing while a worker may not have sent its first sign yet.
    lacks: list[Lack] | None


class System:
    """Says what the server knows about itself, and keeps what holds for all projects.

    ``catalog`` is what it runs with.
    """

    def __init__(
        self, database: Database, catalog: Catalog, workers: Workers, queue: Queue
    ) -> None:
        self.catalog = catalog
        self._database = database
        self._workers = workers
        self._queue = queue

    async def settings(self) -> SettingsForAll:
        """Return what a person set for all projects."""
        async with self._database.transaction() as data:
            return await data.settings_for_all.read()

    async def keep_settings(
        self, settings: SettingsForAll, *, by: UUID | None = None
    ) -> SettingsForAll:
        """Store the settings in place of the ones before.

        An agent gets a text with its next turn. ``by`` is the user who does it.
        Settings that are the same leave who changed them last as it was.
        """
        async with self._database.transaction() as data:
            before = await data.settings_for_all.read(lock=True)
            if _values_of(settings) != _values_of(before):
                await data.settings_for_all.keep(settings, by)
            return await data.settings_for_all.read()

    async def standing(self) -> Standing:
        workers = self._workers.there()
        async with self._database.transaction() as data:
            projects = await data.projects.every(archived=False)
        lacks = None
        if self._workers.has_heard_all:
            lacks = _lacks([one.sign for one in workers], self.catalog, projects)
        return Standing(
            started_at=self._workers.started_at,
            revision=await self._database.revision(),
            newest_revision=newest_revision(),
            load=await self._queue.load(),
            workers=workers,
            lacks=lacks,
        )


def _lacks(
    signs: Collection[WorkerSign], catalog: Catalog, projects: Iterable[Project]
) -> list[Lack]:
    """Return what no worker can do, in the order of the abilities and the names."""
    found: dict[_Need, Lack] = {}

    def lack_of(need: _Need) -> Lack | None:
        if any(_meets(sign, need) for sign in signs):
            return None
        return found.setdefault(need, Lack(need.ability, need.name))

    for kind in catalog.types:
        for need in _needs_of_type(kind, catalog):
            if (lack := lack_of(need)) is not None:
                lack.types.append(kind.name)
    for project in projects:
        for need in _needs_of_project(project):
            if (lack := lack_of(need)) is not None:
                lack.projects.append(project)
    order = list(Ability)
    return sorted(
        found.values(), key=lambda one: (order.index(one.ability), one.name or "")
    )


def _needs_of_type(kind: AgentType, catalog: Catalog) -> set[_Need]:
    needs = {_Need(Ability.MODEL, kind.model)}
    if "search_web" in kind.tools:
        needs.add(_Need(Ability.SEARCH))
    if "run_command" in kind.tools:
        needs.add(_Need(Ability.COMMANDS))
        if (check := catalog.check_of(kind)) is not None:
            needs.add(_Need(Ability.MODEL, check.judge))
    return needs


def _needs_of_project(project: Project) -> Iterator[_Need]:
    if project.coordinator_model is not None:
        yield _Need(Ability.MODEL, project.coordinator_model)
    if project.files_at == FilePlace.DISK:
        yield _Need(Ability.DISK)
    if project.repository is not None:
        made = project.makes_repository
        yield _Need(Ability.REPOSITORY, project.repository, is_made=made)
    for name in project.folders:
        yield _Need(Ability.FOLDER, name)


def _values_of(settings: SettingsForAll) -> tuple[str, str, ProjectDefaults]:
    """Return what somebody can set. A value that is missing is its first one."""
    return (
        settings.writing_rules,
        settings.answer_language,
        ProjectDefaults(**settings.new_project),
    )


def _meets(sign: WorkerSign, need: _Need) -> bool:
    match need.ability:
        case Ability.MODEL:
            return need.name in sign.models
        case Ability.SEARCH:
            return sign.searches_web
        case Ability.COMMANDS:
            return sign.runs_commands
        case Ability.DISK:
            return sign.reaches_disk
        case Ability.REPOSITORY:
            return _can_be_in(sign.repositories, need)
        case Ability.FOLDER:
            return _can_be_in(sign.folders, need)


def _can_be_in(below: Below | None, need: _Need) -> bool:
    """Say whether a worker may have a folder. Only a whole list can deny it."""
    if below is None:
        return False
    if need.is_made or not below.whole or need.name is None:
        return True
    # Some machines tell capital letters apart and some do not.
    return need.name.casefold() in {name.casefold() for name in below.names}

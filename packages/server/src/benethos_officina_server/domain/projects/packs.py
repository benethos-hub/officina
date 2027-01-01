"""Let a worker pack the repository of a project, and keep the pack for a person."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.messages import Refused
from benethos_officina_common.messaging.files import parts_of
from benethos_officina_common.messaging.packs import (
    BeginPack,
    NamedState,
    PackFailed,
    PackNoted,
    PackNotWanted,
    SavePackPart,
    TellStates,
    WantedState,
)
from benethos_officina_common.messaging.turns import PackRepository, Remote, Source
from benethos_officina_common.states import PackState, ProjectAct
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.projects.unpacking import (
    Unpacking,
    UnsafePackError,
    unpacking,
)
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.tasks import Queue
from benethos_officina_server.shared.packs import StoredPack
from benethos_officina_server.shared.records import Project

# The layers above take the last one from here and not from the data.
__all__ = [
    "PackGoneError",
    "PackRefusedError",
    "RepositoryPacks",
    "StoredPack",
    "gone_at",
]

# The most bytes of a pack. It lies in the database.
MOST_BYTES: Final = 200_000_000
_KEPT_FOR: Final = timedelta(hours=24)
# How often a worker can take the task and bring nothing.
_ATTEMPTS: Final = 3
# A worker that packs a large repository is not heard for a while. One that is lost
# leaves its task to another one long before.
_SILENT_FOR: Final = timedelta(minutes=30)
_WITHIN: Final = timedelta(hours=3)
# How often the server looks for the packs whose time is over, in seconds.
_LOOK_EVERY: Final = 60.0

_NO_REPOSITORY: Final = "The project has no repository."
_NOTHING_YET: Final = (
    "The repository of the project is made with its first run. There is nothing to pack"
    " yet."
)
_ANOTHER_STATE: Final = (
    "The repository is being packed in another state. This one can be asked for when"
    " that came to its end."
)
_NOBODY_CAME: Final = (
    "No worker packed the repository within three hours. It can be asked for again."
)
_GIVEN_UP: Final = (
    "To pack the repository was begun three times and never came to its end."
)

_NOT_SAFE: Final = (
    "The pack that a worker brought cannot be unpacked safely. The repository can be"
    " packed again."
)

_log = logging.getLogger(__name__)


class PackRefusedError(Exception):
    """The repository of a project cannot be packed. The text says why."""


class PackGoneError(Exception):
    """A pack was deleted, or another one took its place."""


def gone_at(pack: StoredPack) -> datetime | None:
    """Return when a pack is deleted, or ``None`` when it is not ready."""
    return pack.changed_at + _KEPT_FOR if pack.state == PackState.READY else None


class RepositoryPacks:
    """The newest pack of each project."""

    def __init__(self, database: Database, live: Live, queue: Queue) -> None:
        self._database = database
        self._live = live
        self._queue = queue
        self._new = asyncio.Event()

    async def ask(
        self, project_id: UUID, wanted: WantedState | None = None, *, by: UUID
    ) -> StoredPack:
        """Ask for a pack, and return the one that waits or is made already.

        ``wanted`` is the state to pack. Without it that is where a new thread would
        start. It takes the place of one that ended. Raise ``UnknownProjectError``, or
        ``PackRefusedError`` with the reason. ``by`` is the user who asks.
        It is kept with a pack that begins.
        """
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            await _refuse(data, project)
            pack = await data.packs.of_project(project_id, _KEPT_FOR)
            if pack is not None and _at_work(pack):
                if pack.wanted != wanted:
                    raise PackRefusedError(_ANOTHER_STATE)
                return pack
            if wanted is not None:
                _refuse_unknown(pack, wanted)
            await data.packs.begin(uuid4(), project_id, wanted)
            await data.project_steps.add(project_id, ProjectAct.REPOSITORY_PACKED, by)
            pack = await data.packs.of_project(project_id, _KEPT_FOR)
        if pack is None:
            raise UnknownProjectError(str(project_id))
        self._tell(project_id)
        self.wake()
        return pack

    async def of_project(self, project_id: UUID) -> StoredPack | None:
        """Return the pack of a project, or raise ``UnknownProjectError``."""
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            return await data.packs.of_project(project_id, _KEPT_FOR)

    async def ready(self, project_id: UUID) -> StoredPack | None:
        """Return the pack that a person can take along, if there is one."""
        pack = await self.of_project(project_id)
        return pack if pack is not None and pack.state == PackState.READY else None

    async def unpacked(self, pack: StoredPack) -> Unpacking:
        """Return the files of a pack that is ready.

        Raise ``PackGoneError``, also while they are read, or ``UnsafePackError``.
        """

        async def load(number: int) -> bytes:
            async with self._database.transaction() as data:
                return await _part(data, pack.id, number)

        return await unpacking(pack.size or 0, load)

    async def parts(self, pack: StoredPack) -> AsyncIterator[bytes]:
        """Return a pack as it is stored. Raise ``PackGoneError``, also in between."""
        for number in range(1, parts_of(pack.size or 0) + 1):
            async with self._database.transaction() as data:
                part = await _part(data, pack.id, number)
            yield part

    async def begin(self, asked: BeginPack) -> PackNoted | PackNotWanted:
        """Let a worker pack, unless nobody waits for it any more."""
        async with self._database.transaction() as data:
            pack = await data.packs.lock(asked.pack)
            if pack is None or not _at_work(pack) or asked.attempt < pack.attempt:
                return PackNotWanted()
            if asked.attempt == pack.attempt:
                return PackNoted()
            wanted = asked.attempt <= _ATTEMPTS
            if wanted:
                await data.packs.take(pack.id, asked.attempt)
            else:
                await data.packs.fail(pack.id, _GIVEN_UP)
        self._tell(pack.project_id)
        return PackNoted() if wanted else PackNotWanted()

    async def name_states(self, told: TellStates) -> PackNoted | PackNotWanted:
        """Keep which branches and tags there are."""
        async with self._database.transaction() as data:
            pack = await data.packs.lock(told.pack)
            if pack is None or told.attempt != pack.attempt:
                return PackNotWanted()
            if pack.state != PackState.PACKING:
                return PackNotWanted()
            await data.packs.name_states(pack.id, told.states)
        self._tell(pack.project_id)
        return PackNoted()

    async def save_part(
        self, part: SavePackPart
    ) -> PackNoted | PackNotWanted | Refused:
        """Store a part of a pack. With the last one it is ready, or it failed."""
        async with self._database.transaction() as data:
            pack = await data.packs.lock(part.pack)
            if pack is None or part.attempt != pack.attempt:
                return PackNotWanted()
            if pack.state == PackState.READY and part.commit == pack.commit:
                return PackNoted()
            if pack.state != PackState.PACKING:
                return PackNotWanted()
            given_up = None
            if part.size > MOST_BYTES:
                given_up = _too_large(part.size)
            elif (wrong := await _why_refused(data, pack, part)) is not None:
                return Refused(reason=wrong)
            elif not await _store(data, part):
                return PackNoted()
            elif not await _is_safe(data, part):
                given_up = _NOT_SAFE
            if given_up is not None:
                await data.packs.fail(pack.id, given_up)
        self._tell(pack.project_id)
        return PackNoted() if given_up is None else PackNotWanted()

    async def failed(self, told: PackFailed) -> PackNoted | PackNotWanted:
        """Keep for a person why there is no pack."""
        async with self._database.transaction() as data:
            pack = await data.packs.lock(told.pack)
            if pack is None or told.attempt != pack.attempt:
                return PackNotWanted()
            if pack.state == PackState.FAILED:
                return PackNoted()
            if pack.state != PackState.PACKING:
                return PackNotWanted()
            project = await data.projects.one(pack.project_id)
            await data.packs.fail(pack.id, _in_words(told, project, pack.wanted))
        self._tell(pack.project_id)
        return PackNoted()

    def wake(self) -> None:
        """Say that a pack waits, or that the server is to stop."""
        self._new.set()

    async def publish(self) -> None:
        """Ask the workers for every pack that they were not asked for yet."""
        async with self._database.transaction() as data:
            waiting = await data.packs.unpublished()
            sources = [await _source_of(data, one.project_id) for one in waiting]
        for pack, source in zip(waiting, sources, strict=True):
            if source is None:
                continue
            await self._queue.publish(
                PackRepository(
                    id=pack.id,
                    source=source,
                    wanted=pack.wanted,
                    most_bytes=MOST_BYTES,
                )
            )
            async with self._database.transaction() as data:
                await data.packs.mark_published(pack.id)

    async def look_after(self) -> None:
        """End what takes too long, and delete what a person had time to take along."""
        async with self._database.transaction() as data:
            late = await data.packs.asked_before(_WITHIN)
            for pack in late:
                await data.packs.fail(pack.id, _NOBODY_CAME)
            silent = await data.packs.silent_for(_SILENT_FOR)
            for pack in silent:
                await data.packs.begin_anew(pack.id, uuid4())
            gone = await data.packs.delete_ended(_KEPT_FOR)
        for project_id in {*gone, *(one.project_id for one in (*late, *silent))}:
            self._tell(project_id)

    async def run(self, stop: asyncio.Event, *, interval: float = 5.0) -> None:
        """Publish and look after the packs until ``stop`` is set.

        It ends with ``wake``. The interval is for what could not be published before.
        """
        clock, look_at = asyncio.get_running_loop().time, 0.0
        while not stop.is_set():
            self._new.clear()
            try:
                if clock() >= look_at:
                    look_at = clock() + _LOOK_EVERY
                    await self.look_after()
                await self.publish()
            except Exception as error:
                _log.warning("The packs have to wait: %s", type(error).__name__)
            with suppress(TimeoutError):
                async with asyncio.timeout(interval):
                    await self._new.wait()

    def _tell(self, project_id: UUID) -> None:
        self._live.put(Change("project", project_id=project_id))


def _at_work(pack: StoredPack) -> bool:
    return pack.state in (PackState.WAITING, PackState.PACKING)


async def _refuse(data: Transaction, project: Project) -> None:
    if project.repository is None:
        raise PackRefusedError(_NO_REPOSITORY)
    if project.makes_repository and not await data.runs.any_started(project.id):
        raise PackRefusedError(_NOTHING_YET)


def _refuse_unknown(pack: StoredPack | None, wanted: WantedState) -> None:
    """Raise ``PackRefusedError`` for a name that no worker has told.

    Only a worker knows whether there is a commit.
    """
    if wanted.kind == "commit":
        return
    states = None if pack is None else pack.states
    known: tuple[NamedState, ...] = ()
    if states is not None:
        known = states.branches if wanted.kind == "branch" else states.tags
    if wanted.name not in {one.name for one in known}:
        raise PackRefusedError(
            f"The list of the repository has no {wanted.kind} {wanted.name}. The list"
            " is as old as the last pack. A new pack brings a new one."
        )


async def _source_of(data: Transaction, project_id: UUID) -> Source | None:
    """Return where a new thread of a project would start now.

    A worker knows which branch the remote named when it fetched from it last.
    """
    project = await data.projects.one(project_id)
    if project is None or project.repository is None:
        return None
    remote = None
    if project.remote is not None:
        remote = Remote(address=project.remote, branch=project.start_branch)
    return Source(
        repository=project.repository,
        branch=project.start_branch if remote is None else None,
        commit=None,
        thread_branch=None,
        remote=remote,
        # Only a run makes a repository, and only a run commits files.
        make=False,
        largest_file=None,
        start_branch=project.start_branch,
    )


async def _why_refused(
    data: Transaction, pack: StoredPack, part: SavePackPart
) -> str | None:
    """Say what is wrong with a part, or return ``None``."""
    parts = await data.packs.parts(pack.id)
    if part.number > parts + 1:
        return "A part of the pack is missing before this one."
    if parts and (pack.commit, pack.size) != (part.commit, part.size):
        return "The parts are not of the same pack."
    return None


async def _store(data: Transaction, part: SavePackPart) -> bool:
    """Store a part and say whether it was the last one."""
    if await data.packs.parts(part.pack) == 0:
        await data.packs.describe(part)
    await data.packs.add_part(part.pack, part.number, part.content)
    if part.number < parts_of(part.size):
        return False
    await data.packs.finish(part.pack)
    return True


async def _is_safe(data: Transaction, last: SavePackPart) -> bool:
    """Say whether a pack that is whole can be unpacked for a person."""
    try:
        await unpacking(last.size, lambda number: _part(data, last.pack, number))
    except UnsafePackError as error:
        _log.warning("The pack %s is refused: %s", last.pack, error)
        return False
    return True


async def _part(data: Transaction, pack_id: UUID, number: int) -> bytes:
    part = await data.packs.part(pack_id, number)
    if part is None:
        raise PackGoneError(str(pack_id))
    return part


def _in_words(
    told: PackFailed, project: Project | None, wanted: WantedState | None
) -> str:
    if project is None:
        return "The project is not there any more."
    name, branch = project.repository, project.start_branch
    match told.reason:
        case "no_repository" if project.makes_repository:
            return f"The workers that were asked have no repository {name}."
        case "no_repository":
            # No run makes it, also not for a project with a remote.
            return (
                f"The workers that were asked have no repository {name}. A person puts"
                " it into the folder of repositories of a worker, under this name."
            )
        case "no_such_state":
            return _not_there(name, wanted)
        case "no_commit" if branch is not None:
            return f"The repository {name} has no branch {branch}."
        case "no_commit":
            return f"The repository {name} has no commit to pack."
        case "never_fetched":
            return (
                "Nobody has fetched from the remote of the project yet. A run of an"
                " agent that works with the repository does so."
            )
        case "too_large":
            return _too_large(None)
        case "broken":
            return "The repository could not be packed. The log of the worker says why."


def _not_there(name: str | None, wanted: WantedState | None) -> str:
    if wanted is None:
        return f"The repository {name} has no such state."
    if wanted.kind != "commit":
        return f"The repository {name} has no {wanted.kind} {wanted.name} any more."
    return (
        f"The repository {name} has no commit with the hash {wanted.name}, or more than"
        " one begins with it."
    )


def _too_large(size: int | None) -> str:
    most = f"At most {MOST_BYTES // 1_000_000} megabytes are taken along"
    if size is None:
        # The worker stops at a bound and does not know how large it would become. The
        # bound for the files themselves is its own.
        return (
            f"The repository is too large. {most} when it is packed, and its files may"
            " have at most 2 gigabytes before."
        )
    # A pack that is a little too large does not look as if it fitted.
    return f"The packed repository has {-(-size // 1_000_000)} megabytes. {most}."

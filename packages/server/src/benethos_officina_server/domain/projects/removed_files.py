"""Bring a removed file of a project back, or delete it for good."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import FilePlace
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.projects.file_lists import hold
from benethos_officina_server.domain.projects.files import (
    FileRefusedError,
    UnknownFileError,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.files import RemovedFile, StoredFile

# The layers above take this from here and not from the data.
__all__ = ["DAYS_KEPT", "RemovedFile", "RemovedFiles", "gone_at"]

DAYS_KEPT: Final = 30
_KEPT_FOR: Final = timedelta(days=DAYS_KEPT)
_NAME_ON_DISK: Final = (
    "The file lies on a disk of the workers under its old name. It can come back under"
    " that name alone."
)

_log = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class ChosenRemovedFiles:
    """Some removed files, whether others follow, and how many fit."""

    files: Sequence[RemovedFile]
    more: bool
    total: int


def gone_at(file: RemovedFile) -> datetime:
    """Return the time from which on nobody can bring a file back."""
    return file.removed_at + _KEPT_FOR


class RemovedFiles:
    """The files that a person can still bring back."""

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def page(
        self,
        project_id: UUID,
        side: FileSide | None = None,
        text: str = "",
        *,
        skip: int = 0,
        most: int = 20,
    ) -> ChosenRemovedFiles:
        """Return some removed files, or raise ``UnknownProjectError``.

        Without a side they are those of both. Each word of ``text`` stands in the name.
        """
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            every = await data.removed_files.of_project(project_id, _KEPT_FOR)
        words = text.casefold().split()
        found = [
            one
            for one in every
            if side in (None, one.belongs_to) and hold(words, one.name)
        ]
        return ChosenRemovedFiles(
            files=found[skip : skip + most],
            more=len(found) > skip + most,
            total=len(found),
        )

    async def bring_back(
        self,
        project_id: UUID,
        removal: UUID,
        name: str | None = None,
        *,
        by: UUID | None = None,
    ) -> StoredFile:
        """Bring a file back with all its versions, and return the newest one.

        It gets its old name when none is given. Raise ``UnknownProjectError``,
        ``UnknownFileError`` when it is gone, and ``FileRefusedError`` when the name is
        taken. ``by`` is the user who does it. Nothing keeps it yet.
        """
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            file = await _kept(data, project_id, removal)
            name = name or file.name
            if project.files_at == FilePlace.DISK and name != file.name:
                raise FileRefusedError(_NAME_ON_DISK)
            if await data.files.version(project_id, name, None) is not None:
                raise FileRefusedError(f"The project has a file {name} already.")
            await data.removed_files.bring_back(removal, name)
            back = await data.files.version(project_id, name, None)
        if back is None:
            raise UnknownFileError(name)
        self._live.put(Change("project", project_id=project_id))
        return back

    async def delete(
        self, project_id: UUID, removal: UUID, *, by: UUID | None = None
    ) -> None:
        """Delete a removed file for good, or raise as ``bring_back``.

        ``by`` is the user who does it. Nothing keeps it yet.
        """
        async with self._database.transaction() as data:
            if await data.projects.lock(project_id) is None:
                raise UnknownProjectError(str(project_id))
            await _kept(data, project_id, removal)
            await data.removed_files.delete(removal)
        self._live.put(Change("project", project_id=project_id))

    async def delete_old(self) -> None:
        """Delete in every project what nobody can bring back any more."""
        async with self._database.transaction() as data:
            await data.removed_files.delete_older(_KEPT_FOR)

    async def run(self, stop: asyncio.Event, *, interval: float = 3600.0) -> None:
        """Delete what is old at the start and at intervals, until ``stop`` is set."""
        while not stop.is_set():
            try:
                await self.delete_old()
            except Exception as error:
                _log.warning("No old file was deleted: %s", type(error).__name__)
            with suppress(TimeoutError):
                async with asyncio.timeout(interval):
                    await stop.wait()


async def _kept(data: Transaction, project_id: UUID, removal: UUID) -> RemovedFile:
    kept = await data.removed_files.of_project(project_id, _KEPT_FOR)
    for one in kept:
        if one.id == removal:
            return one
    raise UnknownFileError(str(removal))

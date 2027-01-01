"""Bring a removed file of a project back, or delete it for good."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import FilePlace, ProjectAct
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.projects.file_lists import hold
from benethos_officina_server.domain.projects.file_names import why_other_case
from benethos_officina_server.domain.projects.files import (
    FileRefusedError,
    UnknownFileError,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.repeating import repeat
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
        by: UUID,
    ) -> StoredFile:
        """Bring a file back with all its versions, and return the newest one.

        It gets its old name when none is given. Raise ``UnknownProjectError``,
        ``UnknownFileError`` when it is gone, and ``FileRefusedError`` when the name is
        taken. ``by`` is the user who does it.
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
            if reason := await why_other_case(data, project_id, name):
                raise FileRefusedError(reason)
            if name != file.name:
                # A text goes on naming the file as before. It is found by the
                # removal, which bringing back takes away.
                await data.given_files.name_before_of_removal(removal, file.name)
            await data.removed_files.bring_back(removal, name)
            what = ProjectAct.FILE_BROUGHT_BACK
            await data.project_steps.add(project_id, what, by, name)
            back = await data.files.version(project_id, name, None)
        if back is None:
            raise UnknownFileError(name)
        self._live.put(Change("project", project_id=project_id))
        return back

    async def delete(self, project_id: UUID, removal: UUID, *, by: UUID) -> None:
        """Delete a removed file for good, or raise as ``bring_back``.

        ``by`` is the user who does it.
        """
        async with self._database.transaction() as data:
            if await data.projects.lock(project_id) is None:
                raise UnknownProjectError(str(project_id))
            file = await _kept(data, project_id, removal)
            await data.removed_files.delete(removal)
            what = ProjectAct.FILE_DELETED
            await data.project_steps.add(project_id, what, by, file.name)
        self._live.put(Change("project", project_id=project_id))

    async def delete_old(self) -> None:
        """Delete in every project what nobody can bring back any more."""
        async with self._database.transaction() as data:
            await data.removed_files.delete_older(_KEPT_FOR)

    async def run(self, stop: asyncio.Event, *, interval: float = 3600.0) -> None:
        """Delete what is old at the start and at intervals, until ``stop`` is set."""
        failure = "No old file was deleted"
        await repeat(self.delete_old, stop, interval=interval, failure=failure)


async def _kept(data: Transaction, project_id: UUID, removal: UUID) -> RemovedFile:
    # A deletion takes the removal first and its versions after it. Whoever brings them
    # back has to do the same, or each of the two can wait for the other.
    if await data.removed_files.lock(removal):
        for one in await data.removed_files.of_project(project_id, _KEPT_FOR):
            if one.id == removal:
                return one
    raise UnknownFileError(str(removal))

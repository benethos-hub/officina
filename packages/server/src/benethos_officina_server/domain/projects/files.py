"""Keep the files of the projects."""

from __future__ import annotations

from datetime import timedelta
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSide,
    parts_of,
)
from benethos_officina_common.states import Author, FilePlace, ProjectAct
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.projects.file_lists import (
    ChosenFiles,
    WantedFiles,
    choose,
)
from benethos_officina_server.domain.projects.file_names import (
    why_other_case,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.given_files import MOST_IN_ONE_PLACE
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.files import NewFile, StoredFile
from benethos_officina_server.shared.records import Project

# The layers above take this from here and not from the data.
__all__ = ["FileRefusedError", "Files", "StoredFile", "UnknownFileError"]

# A worker that is lost leaves a file without its last parts.
_WAITS_FOR_PARTS: Final = timedelta(hours=1)
ON_DISK: Final = (
    "The files of this project lie on a disk of the workers. The server keeps their"
    " list alone."
)
# What a person is told whose file has a name of the other side.
_ON_OTHER_SIDE: Final = {
    FileSide.ATTACHMENTS: (
        "An attachment has this name. Give it a new version on the page Attachments."
    ),
    FileSide.RESULTS: (
        "A result has this name. Give this file another name, or give the result a new"
        " version on the page Results."
    ),
}


class UnknownFileError(Exception):
    """The project has no such file, or no such version of it."""


class FileRefusedError(Exception):
    """A file cannot be saved. The text says why."""


class Files:
    """The files of each project.

    The server keeps them in parts, or their list alone when they lie on a disk.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def save(
        self,
        project_id: UUID,
        name: str,
        content: bytes,
        side: FileSide = FileSide.ATTACHMENTS,
        *,
        by: UUID,
    ) -> StoredFile:
        """Save a file that a person gives, as the next version of its name.

        A new name is an attachment. A result can only get a new version from a person.
        ``by`` is the user. Raise ``UnknownProjectError`` or ``FileRefusedError``, and
        ``UnknownFileError`` when no result has the name.
        """
        size = len(content)
        new = NewFile(
            uuid4(), project_id, name, size, run_id=None, belongs_to=side, by_id=by
        )
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            _refuse_disk(project)
            await _refuse_other_side(data, new, side)
            if reason := await why_other_case(data, project_id, name):
                raise FileRefusedError(reason)
            await begin_file(data, new)
            for number in range(1, parts_of(new.size) + 1):
                part = content[(number - 1) * FILE_PART : number * FILE_PART]
                await data.files.add_part(new.id, number, part)
            await data.files.finish(new.id)
            stored = _known(await data.files.one(new.id), name)
        self._live.put(Change("project", project_id=project_id))
        return stored

    async def of_project(self, project_id: UUID) -> list[StoredFile]:
        """Return the newest version of each file, in the order of the names.

        Raise ``UnknownProjectError``.
        """
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            return await data.files.newest(project_id)

    async def page(
        self,
        project_id: UUID,
        side: FileSide,
        wanted: WantedFiles,
        *,
        skip: int = 0,
        most: int = 20,
    ) -> ChosenFiles:
        """Return some files of one side, or raise ``UnknownProjectError``."""
        every = await self.of_project(project_id)
        of_side = [one for one in every if one.belongs_to == side]
        return choose(of_side, wanted, skip=skip, most=most)

    async def versions(self, project_id: UUID, name: str) -> list[StoredFile]:
        """Return the versions of a file, the newest first, or raise as ``find``."""
        async with self._database.transaction() as data:
            found = await data.files.versions(project_id, name)
        if not found:
            raise UnknownFileError(name)
        return found

    async def find(
        self, project_id: UUID, name: str, version: int | None = None
    ) -> StoredFile:
        """Return a version of a file that can be handed out, or the newest.

        Raise ``UnknownFileError``, or ``FileRefusedError`` when it lies on a disk.
        """
        async with self._database.transaction() as data:
            if project := await data.projects.one(project_id):
                _refuse_disk(project)
            return _known(await data.files.version(project_id, name, version), name)

    async def part(self, file: StoredFile, number: int) -> bytes:
        """Return a part of a file. Raise ``UnknownFileError`` when it is gone."""
        async with self._database.transaction() as data:
            found = await data.files.part(file.id, number)
        if found is None:
            raise UnknownFileError(file.name)
        return found

    async def remove(self, project_id: UUID, name: str, *, by: UUID) -> None:
        """Remove a file with all its versions, or raise ``UnknownFileError``.

        ``RemovedFiles`` can bring it back for some time. One on a disk stays there and
        leaves the list. ``by`` is the user who does it.
        """
        async with self._database.transaction() as data:
            await data.projects.lock(project_id)
            if not await data.files.remove(project_id, name, Author.PERSON, by):
                raise UnknownFileError(name)
            await data.project_steps.add(project_id, ProjectAct.FILE_REMOVED, by, name)
        self._live.put(Change("project", project_id=project_id))


async def begin_file(data: Transaction, new: NewFile) -> None:
    """Take in a new file in a locked project, or raise ``FileRefusedError``."""
    await data.files.remove_unfinished(new.project_id, _WAITS_FOR_PARTS)
    await refuse_too_much(data, new)
    await data.files.begin(new)


async def _refuse_other_side(data: Transaction, new: NewFile, side: FileSide) -> None:
    """Refuse a file of a person for a side to which its name does not belong."""
    newest = await data.files.version(new.project_id, new.name, None)
    if newest is None and side == FileSide.RESULTS:
        raise UnknownFileError(new.name)
    if newest is not None and newest.belongs_to != side:
        raise FileRefusedError(_ON_OTHER_SIDE[newest.belongs_to])


def _refuse_disk(project: Project) -> None:
    if project.files_at == FilePlace.DISK:
        raise FileRefusedError(ON_DISK)


async def refuse_too_much(data: Transaction, new: NewFile, replaced: int = 0) -> None:
    """``replaced`` is the size of a row that the new file takes the place of."""
    size = await data.files.size_of_all(new.project_id) - replaced + new.size
    if size > MOST_IN_ONE_PLACE:
        raise FileRefusedError(
            f"The files of the project would have more than"
            f" {MOST_IN_ONE_PLACE // 1_000_000} megabytes with this one. Removed files"
            " count as long as they are kept. A person makes room by deleting them for"
            " good, in the list of the removed files."
        )


def _known(file: StoredFile | None, name: str) -> StoredFile:
    if file is None:
        raise UnknownFileError(name)
    return file

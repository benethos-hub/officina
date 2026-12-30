"""The files of a project for one agent in one turn."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Protocol
from uuid import UUID, uuid4

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.files.disk import (
    Disk,
    DiskError,
    FileOnDisk,
    FilesOnDisk,
    NewerOnDiskError,
)
from agent_xt_agents.shared.errors import ServerConnectionError, TurnOverError
from agent_xt_agents.tools.surroundings import (
    FileContent,
    FileInList,
    NewVersion,
    OutdatedError,
    ProjectFiles,
)
from agent_xt_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    PartRead,
    ReadPart,
    ReportFile,
    SavePart,
    parts_of,
)
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.messaging.turns import Briefing
from agent_xt_common.texts import is_file_name


class Reports(Protocol):
    async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
        """Report a file, or raise ``TurnOverError``."""
        ...


class FileServer(Reports, Protocol):
    """What the server is asked for files. Each raises ``TurnOverError``."""

    async def save_part(
        self, request: SavePart
    ) -> PartKept | FileSaved | Outdated | NotAllowed: ...

    async def list_files(self, request: ListFiles) -> FilesListed | NotAllowed: ...

    async def read_part(self, request: ReadPart) -> PartRead | NotAllowed: ...


def files_for(
    briefing: Briefing, server: FileServer, agent_id: UUID, disk: Disk | None
) -> ProjectFiles | None:
    """Return the files of the project, or ``None`` when the worker reaches none."""
    if briefing.project_id is None:
        return None
    at_server = FilesAtServer(server, agent_id, briefing.turn)
    if briefing.files_folder is None:
        return at_server
    if disk is None:
        return None
    return FilesAtDisk(disk, briefing.files_folder, briefing.project_id, at_server)


class FilesAtServer:
    """The server keeps the files. They travel in parts."""

    def __init__(self, server: FileServer, agent_id: UUID, turn: int) -> None:
        self.server = server
        self.agent_id = agent_id
        self.turn = turn
        # An agent reads a long file in pieces, one call after another.
        self._last: FileContent | None = None

    async def newest(self) -> tuple[list[FileInList], int]:
        answer = await self.server.list_files(
            ListFiles(agent_id=self.agent_id, turn=self.turn)
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        found = [
            FileInList(
                one.name,
                one.version,
                one.size,
                one.saved_at,
                one.thread,
                one.by_coordinator,
                one.copy_of,
            )
            for one in answer.files
        ]
        return found, answer.left_out

    async def read(self, name: str, version: int | None) -> FileContent:
        if not is_file_name(name):
            raise ToolFailed(f"The project has no file {name}.")
        first = await self._part(name, version, 1)
        # A newer one can be saved meanwhile. The parts belong to one version.
        version = first.file.version
        last = self._last
        if last is not None and (last.name, last.version) == (name, version):
            return last
        parts = [first.content]
        for number in range(2, parts_of(first.file.size) + 1):
            parts.append((await self._part(name, version, number)).content)
        self._last = FileContent(name, version, b"".join(parts))
        return self._last

    async def save(self, new: NewVersion) -> int:
        file_id = uuid4()
        for number in range(1, parts_of(len(new.content)) + 1):
            part = new.content[(number - 1) * FILE_PART : number * FILE_PART]
            answer = await self.server.save_part(
                SavePart(
                    agent_id=self.agent_id,
                    turn=self.turn,
                    file_id=file_id,
                    name=new.name,
                    size=len(new.content),
                    from_workplace=new.from_workplace,
                    copy_of=new.copy_of,
                    number=number,
                    content=part,
                    made_from=new.made_from,
                )
            )
            if isinstance(answer, NotAllowed):
                raise ToolFailed(answer.reason)
            if isinstance(answer, Outdated):
                raise OutdatedError(new.name)
            if isinstance(answer, FileSaved):
                return answer.version
        raise ServerConnectionError("The server did not say that the file is whole.")

    async def _part(self, name: str, version: int | None, number: int) -> PartRead:
        answer = await self.server.read_part(
            ReadPart(
                agent_id=self.agent_id,
                turn=self.turn,
                name=name,
                version=version,
                number=number,
            )
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return answer


class FilesAtDisk:
    """The files lie on a disk. The server knows which of them agents saved."""

    def __init__(
        self, disk: Disk, folder: str, project_id: UUID, listed: FilesAtServer
    ) -> None:
        self._disk = disk
        self._folder = folder
        self._project_id = project_id
        self._listed = listed

    async def newest(self) -> tuple[list[FileInList], int]:
        async with self._opened() as files:
            found = await asyncio.to_thread(files.newest)
        listed, _ = await self._listed.newest()
        known = {(one.name, one.version): one for one in listed}
        return [_in_list(one, known.get((one.name, one.version))) for one in found], 0

    async def read(self, name: str, version: int | None) -> FileContent:
        async with self._opened() as files:
            version, content = await asyncio.to_thread(files.read, name, version)
        return FileContent(name, version, content)

    async def save(self, new: NewVersion) -> int:
        async with self._opened() as files:
            return await save_on_disk(
                files,
                self._listed.server,
                self._listed.agent_id,
                self._listed.turn,
                new,
            )

    @asynccontextmanager
    async def _opened(self) -> AsyncIterator[FilesOnDisk]:
        try:
            yield await asyncio.to_thread(self._disk.of, self._folder, self._project_id)
        except NewerOnDiskError as error:
            raise OutdatedError(str(error)) from None
        except DiskError as error:
            raise ToolFailed(str(error)) from None


def _in_list(file: FileOnDisk, known: FileInList | None) -> FileInList:
    found = FileInList(file.name, file.version, file.size, file.saved_at, thread=None)
    if known is None:
        # What the server does not know a person put there.
        return found
    return replace(
        found,
        thread=known.thread,
        by_coordinator=known.by_coordinator,
        copy_of=known.copy_of,
    )


async def save_on_disk(
    files: FilesOnDisk, server: Reports, agent_id: UUID, turn: int, new: NewVersion
) -> int:
    """Save a file, report it to the server and return its version.

    What the server does not take is removed again. Raise ``DiskError`` then, or
    ``TurnOverError``.
    """
    version = await asyncio.to_thread(files.save, new.name, new.content, new.made_from)
    report = ReportFile(
        agent_id=agent_id,
        turn=turn,
        name=new.name,
        size=len(new.content),
        from_workplace=new.from_workplace,
        copy_of=new.copy_of,
        version=version,
    )
    try:
        answer = await server.report_file(report)
    except TurnOverError:
        await asyncio.to_thread(files.remove, new.name, version)
        raise
    if isinstance(answer, NotAllowed):
        await asyncio.to_thread(files.remove, new.name, version)
        raise DiskError(answer.reason)
    return version

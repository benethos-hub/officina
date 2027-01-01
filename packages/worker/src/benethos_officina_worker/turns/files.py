"""The files of a project for one agent in one turn."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from typing import Protocol
from uuid import UUID, uuid4

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.descriptions.agent_types import Tool
from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FileSide,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    PartRead,
    ProjectFile,
    ReadPart,
    ReportFile,
    SavePart,
    parts_of,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.texts import is_file_name
from benethos_officina_worker.files.disk import (
    Disk,
    DiskError,
    FileOnDisk,
    FilesOnDisk,
    NewerOnDiskError,
)
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.attachments import READS_FOLDERS, READS_LINKS
from benethos_officina_worker.tools.surroundings import (
    FileContent,
    FileInList,
    Listed,
    NewVersion,
    OutdatedError,
    ProjectFiles,
)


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
    """Return the files of the project or the chat, or ``None`` when there are none.

    There are none either when the worker does not reach them.
    """
    if briefing.project_id is None and briefing.talk is None:
        return None
    at_server = FilesAtServer(server, agent_id, briefing.turn, briefing.type.tools)
    if briefing.files_folder is None or briefing.project_id is None:
        return at_server
    if disk is None:
        return None
    return FilesAtDisk(disk, briefing.files_folder, briefing.project_id, at_server)


class FilesAtServer:
    """The server keeps the files. They travel in parts.

    ``tools`` are those of the agent. They say which links and folders it hears of.
    """

    def __init__(
        self, server: FileServer, agent_id: UUID, turn: int, tools: Collection[Tool]
    ) -> None:
        self.server = server
        self.agent_id = agent_id
        self.turn = turn
        self._tools = frozenset(tools)
        # An agent reads a long file in pieces, one call after another.
        self._last: tuple[ProjectFile, FileContent] | None = None

    async def listed(self) -> Listed:
        answer = await self.server.list_files(
            ListFiles(agent_id=self.agent_id, turn=self.turn)
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        listed = in_list(answer)
        if not self._tools & READS_LINKS:
            listed = replace(listed, links=())
        if not self._tools & READS_FOLDERS:
            listed = replace(listed, folders=())
        return listed

    async def newest(self, name: str) -> FileInList | None:
        if not is_file_name(name):
            return None
        return next(iter((await self.about(name)).files), None)

    async def about(self, name: str) -> Listed:
        """Return what the server says of one name."""
        answer = await self.server.list_files(
            ListFiles(agent_id=self.agent_id, turn=self.turn, name=name)
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return in_list(answer)

    async def read(self, name: str, version: int | None) -> FileContent:
        if not is_file_name(name):
            raise ToolFailed(f"The project has no file {name}.")
        first = await self._part(name, version, 1)
        # A newer one can be saved meanwhile. The parts belong to one version.
        version = first.file.version
        # A file that was removed and given anew has the same name and number again.
        # So all that the server says of it has to be the same.
        if self._last is not None and self._last[0] == first.file:
            return self._last[1]
        parts = [first.content]
        for number in range(2, parts_of(first.file.size) + 1):
            parts.append((await self._part(name, version, number)).content)
        read = FileContent(name, version, b"".join(parts))
        self._last = first.file, read
        return read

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
                    as_attachment=new.as_attachment,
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

    async def listed(self) -> Listed:
        async with self._opened() as files:
            found = await asyncio.to_thread(files.newest)
        return on_disk(found, await self._listed.listed())

    async def newest(self, name: str) -> FileInList | None:
        async with self._opened() as files:
            every = await asyncio.to_thread(files.newest)
        found = [one for one in every if one.name == name]
        if not found:
            return None
        listed = on_disk(found, await self._listed.about(name))
        return next(iter(listed.files), None)

    async def read(self, name: str, version: int | None) -> FileContent:
        async with self._opened() as files:
            version, content = await asyncio.to_thread(files.read, name, version)
        # A disk keeps what a person removed. It is no file of the project.
        if version <= dict((await self._listed.about(name)).removed).get(name, 0):
            raise ToolFailed(f"The project has no file {name}.")
        return FileContent(name, version, content)

    async def save(self, new: NewVersion) -> int:
        if new.as_attachment:
            raise ToolFailed(
                "The files of this project lie on a disk. Only a person puts an"
                " attachment there, by hand. Suggest it in your answer."
            )
        async with self._opened() as files:
            if new.made_from == 0:
                # The agent sees no file of the name. The disk can still have one.
                left = await self._left_of_removed(files, new.name)
                new = replace(new, made_from=left)
            return await save_on_disk(
                files,
                self._listed.server,
                self._listed.agent_id,
                self._listed.turn,
                new,
            )

    async def _left_of_removed(self, files: FilesOnDisk, name: str) -> int:
        """Return the version of a removed result that the disk has, or 0."""
        every = await asyncio.to_thread(files.newest)
        left = next((one.version for one in every if one.name == name), 0)
        if not left:
            return 0
        removed = dict((await self._listed.about(name)).removed)
        return left if left <= removed.get(name, 0) else 0

    @asynccontextmanager
    async def _opened(self) -> AsyncIterator[FilesOnDisk]:
        try:
            yield await asyncio.to_thread(self._disk.of, self._folder, self._project_id)
        except NewerOnDiskError as error:
            raise OutdatedError(str(error)) from None
        except DiskError as error:
            raise ToolFailed(str(error)) from None


def in_list(answer: FilesListed) -> Listed:
    """Return what the server says of a project, whether the agent opens it or not."""
    files = tuple(
        FileInList(
            one.name,
            one.version,
            one.size,
            one.saved_at,
            one.thread,
            one.by_coordinator,
            one.belongs_to,
            one.copy_of,
        )
        for one in answer.files
    )
    return Listed(
        files,
        answer.attachments_left_out,
        answer.results_left_out,
        tuple(one.name for one in answer.links),
        answer.folders,
        tuple((one.name, one.version) for one in answer.removed),
    )


def on_disk(found: list[FileOnDisk], listed: Listed) -> Listed:
    """Return what lies on a disk, with what the server knows of it.

    The server lists what agents saved there. A file of which it knows no version is
    from a person. So is a version that it does not know. When the server left results
    out of its list, a file that it does not name can be either. Such a file is counted
    and not listed. What is left of a result that a person removed is no file of the
    project.
    """
    names = {one.name for one in listed.files}
    known = {(one.name, one.version): one for one in listed.files}
    removed = dict(listed.removed)
    files, unsure = [], 0
    for one in found:
        if one.name not in names and one.version <= removed.get(one.name, 0):
            continue
        if listed.results_left_out and one.name not in names:
            unsure += 1
            continue
        saved = known.get((one.name, one.version))
        files.append(
            FileInList(
                one.name,
                one.version,
                one.size,
                one.saved_at,
                None if saved is None else saved.thread,
                saved is not None and saved.by_coordinator,
                FileSide.RESULTS if one.name in names else FileSide.ATTACHMENTS,
                None if saved is None else saved.copy_of,
            )
        )
    results = min(listed.results_left_out, unsure)
    return replace(
        listed,
        files=tuple(files),
        attachments_left_out=unsure - results,
        results_left_out=results,
    )


async def save_on_disk(
    files: FilesOnDisk, server: Reports, agent_id: UUID, turn: int, new: NewVersion
) -> int:
    """Save a file, report it to the server and return its version.

    What the server does not take is removed again, also when the report did not
    reach it. Raise ``DiskError`` for its refusal.
    """
    version = await _write_to_disk(files, new)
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
    except BaseException:
        # The call is made again. A file that stayed would count as saved by then,
        # and the server would never list it.
        await _take_back(files, new.name, version)
        raise
    if isinstance(answer, NotAllowed):
        await asyncio.to_thread(files.remove, new.name, version)
        raise DiskError(answer.reason)
    return version


async def _write_to_disk(files: FilesOnDisk, new: NewVersion) -> int:
    saving = asyncio.ensure_future(
        asyncio.to_thread(files.save, new.name, new.content, new.made_from)
    )
    try:
        return await asyncio.shield(saving)
    except asyncio.CancelledError:
        # The thread goes on, and nobody would report what it saves.
        with suppress(DiskError):
            await _take_back(files, new.name, await saving)
        raise


async def _take_back(files: FilesOnDisk, name: str, version: int) -> None:
    """Remove a version that was just saved. What kept it from the server counts."""
    with suppress(DiskError):
        await asyncio.to_thread(files.remove, name, version)

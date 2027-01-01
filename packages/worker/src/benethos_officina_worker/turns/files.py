"""The files of a project for one agent in one turn."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from typing import Protocol
from uuid import UUID, uuid4

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.descriptions.agent_types import Tool
from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    PartRead,
    ProjectFile,
    ReadPart,
    SavePart,
    parts_of,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.texts import is_file_name
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.attachments import READS_LINKS
from benethos_officina_worker.tools.surroundings import (
    FileContent,
    FileInList,
    Listed,
    NewVersion,
    OutdatedError,
    ProjectFiles,
)


class FileServer(Protocol):
    """What the server is asked for files. Each raises ``TurnOverError``."""

    async def save_part(
        self, request: SavePart
    ) -> PartKept | FileSaved | Outdated | NotAllowed: ...

    async def list_files(self, request: ListFiles) -> FilesListed | NotAllowed: ...

    async def read_part(self, request: ReadPart) -> PartRead | NotAllowed: ...


def files_for(
    briefing: Briefing, server: FileServer, agent_id: UUID
) -> ProjectFiles | None:
    """Return the files of the project or the chat, or ``None`` when there are none."""
    if briefing.project_id is None and briefing.talk is None:
        return None
    return FilesAtServer(server, agent_id, briefing.turn, briefing.type.tools)


class FilesAtServer:
    """The server keeps the files. They travel in parts.

    ``tools`` are those of the agent. They say whether it hears of links.
    """

    def __init__(
        self, server: FileServer, agent_id: UUID, turn: int, tools: Collection[Tool]
    ) -> None:
        self._server = server
        self._agent_id = agent_id
        self._turn = turn
        self._tools = frozenset(tools)
        # An agent reads a long file in pieces, one call after another.
        self._last: tuple[ProjectFile, FileContent] | None = None

    async def listed(self) -> Listed:
        listed = await self._about(None)
        if not self._tools & READS_LINKS:
            listed = replace(listed, links=())
        return listed

    async def newest(self, name: str) -> FileInList | None:
        if not is_file_name(name):
            return None
        return next(iter((await self._about(name)).files), None)

    async def _about(self, name: str | None) -> Listed:
        """Return what the server says of one name, or of the whole project."""
        answer = await self._server.list_files(
            ListFiles(agent_id=self._agent_id, turn=self._turn, name=name)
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
            answer = await self._server.save_part(
                SavePart(
                    agent_id=self._agent_id,
                    turn=self._turn,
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
        answer = await self._server.read_part(
            ReadPart(
                agent_id=self._agent_id,
                turn=self._turn,
                name=name,
                version=version,
                number=number,
            )
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return answer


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
    )

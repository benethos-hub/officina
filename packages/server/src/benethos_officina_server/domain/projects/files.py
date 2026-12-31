"""Keep the files of the projects."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import timedelta
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.descriptions.agent_types import (
    PROJECT_FILE_TOOLS,
    SAVING_TOOLS,
    Tool,
)
from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FileSide,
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
from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import Author, FilePlace, ProjectAct
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.copies import is_in_console
from benethos_officina_server.domain.projects.attachments import (
    side_of,
    why_not_there,
)
from benethos_officina_server.domain.projects.file_lists import (
    ChosenFiles,
    WantedFiles,
    choose,
)
from benethos_officina_server.domain.projects.file_names import (
    why_only_on_disk,
    why_other_case,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.projects.told_files import (
    listed,
    told,
    told_in_chat,
    with_removed,
)
from benethos_officina_server.domain.runs.given_files import MOST_IN_ONE_PLACE
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.chats import Chat
from benethos_officina_server.shared.files import NewFile, StoredFile
from benethos_officina_server.shared.records import Project

# The layers above take this from here and not from the data.
__all__ = ["FileRefusedError", "Files", "StoredFile", "UnknownFileError"]

# A worker that is lost leaves a file without its last parts.
_WAITS_FOR_PARTS: Final = timedelta(hours=1)
# A tool that changes a file reads it first.
_READING_TOOLS: Final = PROJECT_FILE_TOOLS - {
    "save_text",
    "save_result",
    "save_attachment",
}
_NO_PROJECT: Final = "Only a project has files. This run belongs to none."
_ON_DISK: Final = (
    "The files of this project lie on a disk of the workers. The server keeps their"
    " list alone."
)
# What an agent is told that saves under the name of an attachment on a disk. Not even
# the coordinator changes one there.
# What an agent is told whose text would become the next version of a copy.
_OF_A_COPY: Final = (
    "{name} is a copy of {path} in the repository. A change here would not reach it."
    " {instead}"
)
_BY_A_THREAD: Final = "Let a thread change it there."
_BY_ITSELF: Final = (
    "Save yours under another name, or say in your answer what has to change there."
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
        by: UUID | None = None,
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
            await _begin(data, new)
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

    async def remove(
        self, project_id: UUID, name: str, *, by: UUID | None = None
    ) -> None:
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

    async def save_part(
        self, request: SavePart
    ) -> PartKept | FileSaved | Outdated | NotAllowed | TurnOver:
        """Keep a part of a file that an agent saves. With the last one it is saved.

        A part that is stored already is confirmed again.
        """
        async with self._database.transaction() as data:
            project = await _project_of(data, request, SAVING_TOOLS, lock=True)
            if not isinstance(project, Project):
                return project
            if project.files_at == FilePlace.DISK:
                return NotAllowed(reason=_ON_DISK)
            newest = await data.files.version(project.id, request.name, None)
            new = NewFile(
                request.file_id,
                project.id,
                request.name,
                request.size,
                await data.agents.run_of(request.agent_id),
                request.copy_of,
                side_of(newest, request),
            )
            file = await data.files.one(new.id)
            is_saved = file is not None and file.version is not None
            if not is_saved:
                # Somebody can save one of this name between two parts.
                refusal = await _why_not(data, newest, request, new)
                if refusal is not None:
                    return refusal
            if file is None and request.number == 1:
                try:
                    await _begin(data, new)
                except FileRefusedError as error:
                    return NotAllowed(reason=str(error))
            elif file is None or not _is_same(file, new):
                return NotAllowed(reason="The server does not know this file.")
            elif file.version is not None:
                return FileSaved(version=file.version)
            await data.files.add_part(new.id, request.number, request.content)
            if await data.files.parts(new.id) < parts_of(new.size):
                return PartKept()
            version = await data.files.finish(new.id)
        self._live.put(Change("project", project_id=project.id))
        return FileSaved(version=version)

    async def report_file(
        self, request: ReportFile
    ) -> FileSaved | NotAllowed | TurnOver:
        """Take a file into the list that a worker saved on the disk."""
        async with self._database.transaction() as data:
            project = await _project_of(data, request, SAVING_TOOLS, lock=True)
            if not isinstance(project, Project):
                return project
            if project.files_at == FilePlace.SERVER:
                return NotAllowed(reason="The server keeps the files of this project.")
            run_id = await data.agents.run_of(request.agent_id)
            new = NewFile(
                uuid4(),
                project.id,
                request.name,
                request.size,
                run_id,
                request.copy_of,
            )
            known = await data.files.version(project.id, new.name, None)
            if known is None and (
                reason := await why_only_on_disk(
                    data, project.id, new.name, request.version
                )
            ):
                return NotAllowed(reason=reason)
            if reason := await why_other_case(data, project.id, new.name):
                return NotAllowed(reason=reason)
            # The version right before it counts. When a person put that one there, the
            # list does not have it.
            before = await data.files.version(project.id, new.name, request.version - 1)
            if (refusal := await _why_no_text(data, before, request)) is not None:
                return refusal
            # A report that comes again replaces its row, whose bytes count already.
            same = await data.files.version(project.id, new.name, request.version)
            try:
                await _refuse_too_much(data, new, 0 if same is None else same.size)
            except FileRefusedError as error:
                return NotAllowed(reason=str(error))
            await data.files.put_in_list(new, request.version)
        self._live.put(Change("project", project_id=project.id))
        return FileSaved(version=request.version)

    async def list_files(
        self, request: ListFiles
    ) -> FilesListed | NotAllowed | TurnOver:
        """Tell a worker what the project of an agent has beside its repository.

        Every agent can hear of it, since one that opens nothing can spawn one that
        does. A coordinator reads neither links nor folders. A file that is asked for by
        its name is found however many there are.
        """
        async with self._database.transaction() as data:
            project = await _place_of(data, request, None)
            if isinstance(project, Chat):
                given = await data.given_files.in_chat(project.id, request.name)
                return FilesListed(files=tuple(told_in_chat(one) for one in given))
            if not isinstance(project, Project):
                return project
            if request.name is not None:
                file = await data.files.version(project.id, request.name, None)
                if file is not None:
                    return FilesListed(files=(told(file),))
                none = FilesListed(files=())
                return await with_removed(data, project, none, request.name)
            run_id = await data.agents.run_of(request.agent_id)
            run = None if run_id is None else await data.runs.one(run_id)
            leads = run is not None and await is_in_console(data, run)
            found = await data.files.newest(project.id) if request.with_files else []
            answer = await with_removed(data, project, listed(found))
        if leads:
            return answer
        links = tuple(ProjectLink(**one) for one in project.links)
        return answer.model_copy(update={"links": links, "folders": project.folders})

    async def read_part(self, request: ReadPart) -> PartRead | NotAllowed | TurnOver:
        """Hand a part of a file to a worker."""
        async with self._database.transaction() as data:
            project = await _place_of(data, request, _READING_TOOLS)
            if isinstance(project, Chat):
                return await _part_in_chat(data, project, request)
            if not isinstance(project, Project):
                return project
            if project.files_at == FilePlace.DISK:
                return NotAllowed(reason=_ON_DISK)
            file = await data.files.version(project.id, request.name, request.version)
            if file is None:
                which = f"version {request.version} of " if request.version else ""
                return NotAllowed(
                    reason=f"The project has no {which}file {request.name}."
                )
            content = await data.files.part(file.id, request.number)
        if content is None:
            return NotAllowed(reason=f"The file {file.name} has no such part.")
        return PartRead(file=told(file), content=content)


async def _project_of(
    data: Transaction,
    request: SavePart | ReportFile | ListFiles | ReadPart,
    tools: Collection[Tool] | None,
    *,
    lock: bool = False,
) -> Project | NotAllowed | TurnOver:
    """Return the project of the agent whose turn a worker has, as ``_place_of``."""
    place = await _place_of(data, request, tools, lock=lock)
    return NotAllowed(reason=_NO_PROJECT) if isinstance(place, Chat) else place


async def _place_of(
    data: Transaction,
    request: SavePart | ReportFile | ListFiles | ReadPart,
    tools: Collection[Tool] | None,
    *,
    lock: bool = False,
) -> Project | Chat | NotAllowed | TurnOver:
    """Return where the files of the agent lie whose turn a worker has.

    Its type has to name one of the tools, when there are any.
    """
    run_id = await data.agents.run_of(request.agent_id)
    project = None if run_id is None else await data.projects.of_run(run_id)
    if project is not None and lock:
        # Always before the agent, as everywhere.
        project = await data.projects.lock(project.id)
    agent = await data.agents.lock(request.agent_id)
    if agent is None or request.turn != agent.turn or not agent.turn_open:
        return TurnOver()
    place: Project | Chat | None = project
    if place is None:
        place = await data.chats.of_run(agent.run_id)
    if place is None:
        return NotAllowed(reason=_NO_PROJECT)
    if tools is not None and not set(tools) & set(agent.type.tools):
        return NotAllowed(reason="The type of this agent names no tool for that.")
    return place


async def _part_in_chat(
    data: Transaction, chat: Chat, request: ReadPart
) -> PartRead | NotAllowed:
    """Hand out a part of a file that a person sent into a chat. It has one version."""
    given = await data.given_files.in_chat(chat.id, request.name)
    if not given or request.version not in (None, given[0].version):
        return NotAllowed(reason=f"The chat has no such file {request.name}.")
    content = await data.files.part(given[0].id, request.number)
    if content is None:
        return NotAllowed(reason=f"The file {request.name} has no such part.")
    return PartRead(file=told_in_chat(given[0]), content=content)


async def _begin(data: Transaction, new: NewFile) -> None:
    """Take in a new file in a locked project, or raise ``FileRefusedError``."""
    await data.files.remove_unfinished(new.project_id, _WAITS_FOR_PARTS)
    await _refuse_too_much(data, new)
    await data.files.begin(new)


async def _refuse_other_side(data: Transaction, new: NewFile, side: FileSide) -> None:
    """Refuse a file of a person for a side to which its name does not belong."""
    newest = await data.files.version(new.project_id, new.name, None)
    if newest is None and side == FileSide.RESULTS:
        raise UnknownFileError(new.name)
    if newest is not None and newest.belongs_to != side:
        raise FileRefusedError(_ON_OTHER_SIDE[newest.belongs_to])


async def _why_not(
    data: Transaction, newest: StoredFile | None, request: SavePart, new: NewFile
) -> NotAllowed | Outdated | None:
    """Say why an agent cannot save a file, or return ``None``."""
    if reason := await why_other_case(data, new.project_id, new.name):
        return NotAllowed(reason=reason)
    if (reason := await why_not_there(data, newest, request)) is not None:
        return NotAllowed(reason=reason)
    if (refusal := await _why_no_text(data, newest, request)) is not None:
        return refusal
    version = 0 if newest is None else newest.version
    return None if request.made_from in (None, version) else Outdated()


async def _why_no_text(
    data: Transaction, before: StoredFile | None, request: SavePart | ReportFile
) -> NotAllowed | None:
    """Say why a text cannot follow the version ``before``, or return ``None``.

    Nobody would carry its changes into the repository when that one is a copy. A file
    of a workplace can take its place.
    """
    if request.from_workplace or before is None or before.copy_of is None:
        return None
    run_id = await data.agents.run_of(request.agent_id)
    run = None if run_id is None else await data.runs.one(run_id)
    leads = run is not None and await is_in_console(data, run)
    return NotAllowed(
        reason=_OF_A_COPY.format(
            name=before.name,
            path=before.copy_of,
            instead=_BY_A_THREAD if leads else _BY_ITSELF,
        )
    )


def _refuse_disk(project: Project) -> None:
    if project.files_at == FilePlace.DISK:
        raise FileRefusedError(_ON_DISK)


async def _refuse_too_much(data: Transaction, new: NewFile, replaced: int = 0) -> None:
    """``replaced`` is the size of a row that the new file takes the place of."""
    size = await data.files.size_of_all(new.project_id) - replaced + new.size
    if size > MOST_IN_ONE_PLACE:
        raise FileRefusedError(
            f"The files of the project would have more than"
            f" {MOST_IN_ONE_PLACE // 1_000_000} megabytes with this one. Removed files"
            " count as long as they are kept. A person makes room by deleting them for"
            " good, in the list of the removed files."
        )


def _is_same(file: StoredFile, new: NewFile) -> bool:
    """Say whether a part belongs to the file whose first part is stored."""
    names = [one.name for one in fields(NewFile)]
    return all(getattr(file, name) == getattr(new, name) for name in names)


def _known(file: StoredFile | None, name: str) -> StoredFile:
    if file is None:
        raise UnknownFileError(name)
    return file

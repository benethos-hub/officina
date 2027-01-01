"""What the tools of an agent work on."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pydantic_ai import RunContext

from benethos_officina_common.messaging.console import Papers
from benethos_officina_common.messaging.events import MissingNeeds
from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.messaging.requests_to_merge import Requested
from benethos_officina_common.messaging.skills import SkillLoaded
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.containers import Ended
from benethos_officina_worker.shared.folders import Folder, Folders
from benethos_officina_worker.shared.parts import (
    PLACES,
    TEMP,
    PartGoneError,
    Parts,
    Place,
    part_in,
)
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.pictures import Pictures
from benethos_officina_worker.web.pages import Page
from benethos_officina_worker.web.search import Searched


class Commands(Protocol):
    """Checks and runs the shell commands of an agent."""

    # How long a command may take, in seconds.
    within: float
    # Whether a person decides when the judge is unsure.
    asks_person: bool

    async def check(
        self, call_id: str, command: str, skills: tuple[str, ...] = ()
    ) -> Verdict:
        """Return the verdict on a command. It is reported already.

        ``skills`` lie in the workplace as they were loaded.
        """
        ...

    async def run(self, call_id: str, command: str) -> Ended:
        """Run a command. Raise ``ToolFailed`` when that is not possible."""
        ...


class Web(Protocol):
    """Searches the web for an agent and reads what a search found."""

    async def search(self, call_id: str, question: str) -> Searched:
        """Search once. Raise ``ToolFailed`` when nothing was found."""
        ...

    async def read(self, address: str) -> Page:
        """Fetch a page that a search found. Raise ``ToolFailed`` otherwise."""
        ...


@dataclass(frozen=True)
class FileInList:
    """The newest version of a file of the project."""

    name: str
    version: int
    # In bytes.
    size: int
    saved_at: datetime
    # The title of the thread whose run saved it. Without one a person did.
    thread: str | None
    # The thread is the console of the project then.
    by_coordinator: bool = False
    side: FileSide = FileSide.RESULTS
    # The file in the repository, when this is a copy of one.
    copy_of: str | None = None


@dataclass(frozen=True)
class Listed:
    """What a project has beside its repository, as far as an agent is told of it."""

    # The newest version of each file, in no order.
    files: tuple[FileInList, ...] = ()
    # How many more there are of each side.
    attachments_left_out: int = 0
    results_left_out: int = 0
    # Names alone.
    links: tuple[str, ...] = ()
    # Of files on a disk: the newest version of each result that a person removed.
    removed: tuple[tuple[str, int], ...] = ()

    def of(self, side: FileSide) -> list[FileInList]:
        return [one for one in self.files if one.side == side]


@dataclass(frozen=True)
class FileContent:
    """One version of a file of the project."""

    name: str
    version: int
    content: bytes


@dataclass(frozen=True)
class NewVersion:
    """A version of a file of the project that is not saved yet."""

    name: str
    content: bytes
    # The version that it was made from, when that has to be the newest one still. With
    # 0 the project has no file of this name yet.
    made_from: int | None = None
    # Whether it lay in the workplace. Otherwise the agent gave the text itself.
    from_workplace: bool = False
    # The file in the repository, when this is a copy of one.
    copy_of: str | None = None
    # Whether it goes among the attachments.
    as_attachment: bool = False


class OutdatedError(Exception):
    """Somebody saved a newer version of a file meanwhile."""


class ProjectFiles(Protocol):
    """The files of the project of an agent. Each call can raise ``ToolFailed``."""

    async def listed(self) -> Listed:
        """Return the files, and the links that the agent can open."""
        ...

    async def newest(self, name: str) -> FileInList | None:
        """Return the newest version of a file, if the project has it.

        It is found also when there are more files than the list names.
        """
        ...

    async def read(self, name: str, version: int | None) -> FileContent:
        """Return a version of a file, or the newest."""
        ...

    async def save(self, new: NewVersion) -> int:
        """Save the next version of a file and return its number.

        Raise ``OutdatedError`` when the version that it was made from is not the
        newest any more, or when a name that was new is taken.
        """
        ...


@dataclass(frozen=True)
class LoadedSkill:
    skill: SkillLoaded
    # Where its files lie, seen from where a command begins. Missing when the agent
    # has no workplace.
    folder: str | None
    # What it needs and the image of the sandbox does not hold. Missing when nobody
    # looked, since the agent runs no commands.
    missing: MissingNeeds | None


class Skills(Protocol):
    """The skills that an agent may use. Each call can raise ``ToolFailed``."""

    async def load(self, call_id: str, name: str, parts: Parts | None) -> LoadedSkill:
        """Load a skill, and put its files into the workplace when there is one."""
        ...

    async def restore(self, parts: Parts) -> tuple[str, ...]:
        """Put each skill of the workplace there anew that is not as it was loaded.

        Return the names of the skills that lie there now as they were loaded.
        """
        ...

    async def read(self, name: str, path: str) -> bytes:
        """Return the content of a file of a skill."""
        ...


@dataclass(frozen=True)
class Surroundings:
    # The workplace of the agent. Without one it is a folder that is only read. An
    # agent without a workplace has none in a project without a repository.
    works_in: Path | Parts | None
    tree: Tree
    # Missing when the worker can run no command for the agent.
    commands: Commands | None = None
    # What the repository says to agents that work in it, in the words in which this one
    # gets it. Missing without a working copy, and when the repository says nothing.
    from_repository: str | None = None
    # Says of a file of the working copy whether it is in the repository or gets there
    # with the work. It takes the path from the top and the size in bytes. Missing
    # without a working copy.
    in_repository: Callable[[str, int], bool] | None = None
    # Names the branches of agents below that the last commit of the copy does not hold.
    # Missing when the copy is not the agent's own, and when its work does not count.
    not_merged: Callable[[], list[str]] | None = None
    # Missing when the worker does not search.
    web: Web | None = None
    # Missing when the run has no project, and when the files of the project lie on a
    # disk that the worker does not know.
    files: ProjectFiles | None = None
    # Opens the documents and the pictures among them. Missing when the worker runs no
    # containers.
    reader: Reader | None = None
    pictures: Pictures = field(default_factory=Pictures)
    # The version of each file of the project that the agent knows as the newest one,
    # over all its turns.
    versions: dict[str, int] = field(default_factory=dict)
    # The source code behind the links. Missing when the agent reads no link.
    folders: Folders | None = None
    # The files and folders that a coordinator reads, and nothing else below the
    # directory. Another agent reads all of it.
    papers: Papers | None = None
    # Missing when the agent may use none.
    skills: Skills | None = None
    # Takes the credential for the remote out of a text. Missing when the agent does
    # not work with a remote or the project has no credential for it.
    strike: Callable[[str], str] | None = None
    # Says whether a file holds that credential. It is there when ``strike`` is.
    holds: Callable[[bytes], bool] | None = None
    # Opens the request to merge that the run is for, with this text. It returns what
    # became of it, for the server and in words. Missing when the run is for something
    # else, or when there is no remote any more.
    ask_to_merge: Callable[[str], Awaitable[tuple[Requested, str]]] | None = None
    # The folder in the part temp that the tools write into for the agent. Missing when
    # the workplace is its own. They write into the part itself then.
    temp_folder: str | None = None

    @property
    def may_change(self) -> bool:
        return isinstance(self.works_in, Parts)

    def temp_to_write(self) -> Path:
        """Return where a tool writes work in between, or raise ``PartGoneError``."""
        if self.temp_folder is None or not isinstance(self.works_in, Parts):
            return self.directory(TEMP)
        return self.works_in.below_temp(self.temp_folder)

    def directory(self, place: Place | None = None, path: str = "") -> Path:
        """Return the folder that a path may not leave, or raise ``PartGoneError``.

        That is the place. Without one the path itself can lead to a part, as in a
        command. Ask for the folder with every use. A command can have changed the
        workplace.
        """
        if isinstance(self.works_in, Parts):
            return self.works_in.of(place or part_in(path))
        if place is not None:
            raise PartGoneError("You have no workplace. Leave the place out.")
        if self.works_in is None:
            raise PartGoneError(
                "You have no working directory. Name a link to source code as the"
                " place."
            )
        return self.works_in

    async def folder_to_read(self, place: str | None, path: str = "") -> Folder:
        """Return the folder that a path may not leave when it is only read.

        It can be the source behind a link too. Raise
        ``PartGoneError`` or ``FolderError``.
        """
        for part in PLACES:
            if place == part:
                return Folder(self.directory(part))
        if place is None:
            return Folder(self.directory(path=path))
        if self.folders is None:
            # It can be the name of a link that other agents read.
            raise PartGoneError(f"You have no place {place}.")
        return await self.folders.of(place)


Context = RunContext[Surroundings]

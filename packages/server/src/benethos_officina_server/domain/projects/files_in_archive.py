"""Place every version of the files of a project in its archive, and list them there."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import groupby
from typing import Final

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author, FilePlace
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.files import FileRefusedError
from benethos_officina_server.domain.projects.removed_files import (
    DAYS_KEPT,
    RemovedFile,
    gone_at,
)
from benethos_officina_server.domain.projects.thread_in_words import (
    in_one_line,
    name_of,
    when,
)
from benethos_officina_server.shared.archives import PartOfArchive, TextFile
from benethos_officina_server.shared.files import StoredFile
from benethos_officina_server.shared.records import Project

# Files, each with its path in the archive.
type Placed = Mapping[str, StoredFile]

FILES_ON_DISK: Final = (
    "The files of this project lie on a disk of the workers. The server cannot put them"
    " into an archive."
)
_ABOUT: Final = (
    "The folders `attachments` and `results` hold the newest version of each file, and"
    " `older-versions` holds the earlier ones. The folder `removed` holds files that"
    " somebody removed and that can still be brought back. `files.md` lists every"
    " version, with who saved it and with its place in this archive."
)
_SIDES: Final = {FileSide.ATTACHMENTS: "Attachments", FileSide.RESULTS: "Results"}
_REMOVED: Final = "Removed files"


@dataclass(frozen=True)
class FilesOfArchive:
    """The files that go into an archive, and the list of them."""

    placed: Placed
    told: PartOfArchive


@dataclass(frozen=True)
class _File:
    """A file with its versions, as the list has it."""

    name: str
    heading: str
    versions: Placed
    # What the list says of it beside its name.
    about: str = ""


class EveryFile:
    """Gives every version of the files of a project, for its archive."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of_project(self, project: Project) -> FilesOfArchive:
        """Return every version of each file, also of those that were removed.

        Raise ``FileRefusedError`` when they lie on a disk.
        """
        if project.files_at == FilePlace.DISK:
            raise FileRefusedError(FILES_ON_DISK)
        kept_for = timedelta(days=DAYS_KEPT)
        async with self._database.transaction() as data:
            kept = await data.files.every_version(project.id)
            removed = [
                (one, await data.files.removed_together(one.id))
                for one in await data.removed_files.of_project(project.id, kept_for)
            ]
        every = [*_kept(kept), *_removed(removed)]

        async def told() -> AsyncIterator[TextFile]:
            yield TextFile("files.md", project.created_at, _listed(project.name, every))

        placed = {path: file for one in every for path, file in one.versions.items()}
        return FilesOfArchive(placed, PartOfArchive("Files", _ABOUT, told()))


def _kept(every: Sequence[StoredFile]) -> Iterator[_File]:
    """Place the files that are there. They come by name, the newest version first."""
    for name, versions in groupby(every, lambda one: one.name):
        newest, *older = versions
        path = f"{newest.belongs_to}/{name}"
        placed = {path: newest, **_below(f"older-versions/{path}", older)}
        yield _File(name, _SIDES[newest.belongs_to], placed)


def _removed(
    every: Sequence[tuple[RemovedFile, Sequence[StoredFile]]],
) -> Iterator[_File]:
    """Place the removed files. The number tells two apart that had the same name."""
    for number, (gone, versions) in enumerate(every, 1):
        placed = _below(f"removed/{number}-{gone.name}", versions)
        yield _File(gone.name, _REMOVED, placed, _removal(gone))


def _below(folder: str, versions: Sequence[StoredFile]) -> Placed:
    # The name stands in the folder already. Twice, it would make a long path.
    return {
        f"{folder}/version-{one.version}.{one.name.rpartition('.')[2]}": one
        for one in versions
    }


def _listed(project: str, every: Sequence[_File]) -> str:
    parts = [f"# The files of {project}"]
    for heading in (*_SIDES.values(), _REMOVED):
        some = [_lines(one) for one in every if one.heading == heading]
        if some:
            parts += [f"## {heading}", "\n".join(some)]
    if not every:
        parts.append("It has none.")
    return "\n\n".join(parts) + "\n"


def _lines(file: _File) -> str:
    versions = [f"  - {_version(one)}: `{path}`" for path, one in file.versions.items()]
    return "\n".join([f"- `{file.name}`{file.about}", *versions])


def _version(file: StoredFile) -> str:
    if file.run_id is None:
        by = name_of(file.by_user)
    elif file.by_coordinator:
        by = f"run {file.place} of the console"
    else:
        by = f'run {file.place} of the thread "{in_one_line(file.thread or "")}"'
    copy = "" if file.copy_of is None else f", a copy of `{in_one_line(file.copy_of)}`"
    size = "1 byte" if file.size == 1 else f"{file.size:,} bytes"
    said = f"Version {file.version}, {size}{copy}, saved by {by}"
    return f"{said} on {when(file.saved_at)}"


def _removal(file: RemovedFile) -> str:
    by = ""
    if file.removed_by == Author.COORDINATOR:
        by = " by the coordinator"
    elif file.removed_by is not None:
        by = f" by {name_of(file.removed_by_user)}"
    return (
        f", removed{by} on {when(file.removed_at)}. It can be brought back until"
        f" {when(gone_at(file))}."
    )

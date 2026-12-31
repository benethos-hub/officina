"""Pack a project into one archive, for a person who takes it along."""

from __future__ import annotations

from collections.abc import AsyncIterator, Collection
from typing import IO, Final, cast
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from benethos_officina_common.messaging.files import parts_of
from benethos_officina_common.states import FilePlace
from benethos_officina_server.domain.projects.files import FileRefusedError, Files
from benethos_officina_server.shared.files import StoredFile
from benethos_officina_server.shared.records import Project

# What a person may do with an unpacked file: read and write it.
_RIGHTS: Final = 0o644 << 16
_ON_DISK: Final = (
    "The files of this project lie on a disk of the workers. The server cannot put them"
    " into an archive."
)
_NO_REPOSITORY: Final = (
    "The project has the repository `{name}`. It is not in this archive."
)


class _Written:
    """Takes what the archive writes until it is sent."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []

    def write(self, part: bytes) -> int:
        self._parts.append(bytes(part))
        return len(part)

    def flush(self) -> None:
        """Do nothing. The archive asks every file for this."""

    def take(self) -> bytes:
        """Return what was written since the last time."""
        parts, self._parts = self._parts, []
        return b"".join(parts)


async def files_to_pack(project: Project, files: Files) -> list[StoredFile]:
    """Return the newest version of each file of a project.

    Raise ``FileRefusedError`` when they lie on a disk, and ``UnknownProjectError``.
    """
    if project.files_at == FilePlace.DISK:
        raise FileRefusedError(_ON_DISK)
    return await files.of_project(project.id)


async def pack(
    project: Project, chosen: Collection[StoredFile], files: Files
) -> AsyncIterator[bytes]:
    """Return the archive in pieces. No more than a part of a file is held at a time.

    A file that is removed meanwhile is still packed. Raise ``UnknownFileError`` when
    one is deleted for good. The archive then lacks its end with the list of its files.
    """
    written = _Written()
    # It only writes, one piece after the other.
    with ZipFile(
        cast(IO[bytes], written), "w", ZIP_DEFLATED, compresslevel=1
    ) as archive:
        archive.writestr(_entry("project.md", project), described(project))
        yield written.take()
        for file in chosen:
            entry = _entry(f"{file.belongs_to}/{file.name}", file)
            with archive.open(entry, "w") as packed:
                for number in range(1, parts_of(file.size) + 1):
                    part = await files.part(file, number)
                    # That takes some milliseconds. Whoever ends the download never
                    # finds a thread that still writes.
                    packed.write(part)
                    yield written.take()
    yield written.take()


def described(project: Project) -> str:
    """Return what a person entered about a project, as Markdown."""
    parts = [f"# {project.name}", project.description]
    if project.repository is not None:
        parts += ["## Repository", _NO_REPOSITORY.format(name=project.repository)]
    if project.links:
        links = [f"- {one['name']}: {one['address']}" for one in project.links]
        parts += ["## Links", "\n".join(links)]
    if project.folders:
        folders = [f"- {name}" for name in project.folders]
        parts += ["## Folders at the workers", "\n".join(folders)]
    if project.instructions:
        parts += ["## Instructions", project.instructions]
    return "\n\n".join(part for part in parts if part) + "\n"


def _entry(path: str, source: Project | StoredFile) -> ZipInfo:
    """Return the entry of a file, with the time at which its source came."""
    time = source.saved_at if isinstance(source, StoredFile) else source.created_at
    entry = ZipInfo(path, time.timetuple()[:6])
    entry.compress_type, entry.external_attr = ZIP_DEFLATED, _RIGHTS
    if isinstance(source, StoredFile):
        entry.file_size = source.size
    return entry

"""Pack a project into one archive, for a person who takes it along."""

from __future__ import annotations

from collections.abc import AsyncIterator, Collection
from typing import IO, Final, cast
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from benethos_officina_common.messaging.files import parts_of
from benethos_officina_common.states import FilePlace
from benethos_officina_server.domain.projects.files import FileRefusedError, Files
from benethos_officina_server.domain.projects.packs import (
    RepositoryPacks,
    StoredPack,
)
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
_REPOSITORY: Final = (
    "The project has the repository `{name}`. Its files are in `repository.zip`,"
    " without their history. They are those of the commit `{commit}` of {day}{branch}."
)
_FETCHED: Final = (
    "That is the state when an agent fetched from the remote last. It can be older than"
    " what the remote has."
)
_KINDS: Final = {
    "repository": "a repository inside of this one",
    "link": "a link that leads out of it",
    "unsafe_name": "a name that is not safe to unpack",
}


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
    project: Project,
    chosen: Collection[StoredFile],
    files: Files,
    packs: RepositoryPacks | None = None,
    repository: StoredPack | None = None,
) -> AsyncIterator[bytes]:
    """Return the archive in pieces. No more than a part of a file is held at a time.

    ``repository`` is what ``packs`` has of the repository.

    A file that is removed meanwhile is still packed. Raise ``UnknownFileError`` when
    one is deleted for good, and ``PackGoneError`` when a new pack is asked for
    meanwhile. The archive then lacks its end with the list of its files.
    """
    written = _Written()
    # It only writes, one piece after the other.
    with ZipFile(
        cast(IO[bytes], written), "w", ZIP_DEFLATED, compresslevel=1
    ) as archive:
        archive.writestr(_entry("project.md", project), described(project, repository))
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
        if packs is not None and repository is not None:
            with archive.open(_entry_of(repository), "w") as packed:
                async for part in packs.content(repository):
                    packed.write(part)
                    yield written.take()
    yield written.take()


def described(project: Project, repository: StoredPack | None = None) -> str:
    """Return what a person entered about a project, as Markdown.

    ``repository`` is what the archive has of its repository.
    """
    parts = [f"# {project.name}", project.description]
    if project.repository is not None:
        parts += ["## Repository", *_about_repository(project, repository)]
    if project.links:
        links = [f"- {one['name']}: {one['address']}" for one in project.links]
        parts += ["## Links", "\n".join(links)]
    if project.folders:
        folders = [f"- {name}" for name in project.folders]
        parts += ["## Folders at the workers", "\n".join(folders)]
    if project.instructions:
        parts += ["## Instructions", project.instructions]
    return "\n\n".join(part for part in parts if part) + "\n"


def _about_repository(project: Project, pack: StoredPack | None) -> list[str]:
    if pack is None or pack.committed_at is None:
        return [_NO_REPOSITORY.format(name=project.repository)]
    parts = [
        _REPOSITORY.format(
            name=project.repository,
            commit=pack.commit,
            day=f"{pack.committed_at:%Y-%m-%d}",
            branch="" if pack.branch is None else f" on the branch `{pack.branch}`",
        )
    ]
    if project.remote is not None:
        parts.append(_FETCHED)
    if pack.left_out:
        lines = [f"- `{one.path}`: {_KINDS[one.what]}" for one in pack.left_out]
        if pack.more_left_out:
            lines.append(f"- {pack.more_left_out} more")
        parts += ["Not in it are:", "\n".join(lines)]
    return parts


def _entry_of(pack: StoredPack) -> ZipInfo:
    """Return the entry of a repository. It is packed already."""
    time = pack.committed_at or pack.asked_at
    # The format knows no earlier year.
    day = max(time.timetuple()[:6], (1980, 1, 1, 0, 0, 0))
    entry = ZipInfo("repository.zip", day)
    entry.compress_type, entry.external_attr = ZIP_STORED, _RIGHTS
    entry.file_size = pack.size or 0
    return entry


def _entry(path: str, source: Project | StoredFile) -> ZipInfo:
    """Return the entry of a file, with the time at which its source came."""
    time = source.saved_at if isinstance(source, StoredFile) else source.created_at
    entry = ZipInfo(path, time.timetuple()[:6])
    entry.compress_type, entry.external_attr = ZIP_DEFLATED, _RIGHTS
    if isinstance(source, StoredFile):
        entry.file_size = source.size
    return entry

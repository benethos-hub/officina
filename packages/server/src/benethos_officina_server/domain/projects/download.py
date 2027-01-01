"""Pack a project or a part of it into one archive, for a person."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Collection, Sequence
from datetime import datetime
from typing import IO, Any, Final, cast
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from benethos_officina_common.forms_of_secrets import strike_secrets
from benethos_officina_common.messaging.files import FileSide, parts_of
from benethos_officina_common.states import FilePlace
from benethos_officina_server.domain.projects.files import FileRefusedError, Files
from benethos_officina_server.domain.projects.files_in_archive import Placed
from benethos_officina_server.domain.projects.packs import (
    RepositoryPacks,
    StoredPack,
)
from benethos_officina_server.shared import times
from benethos_officina_server.shared.archives import PartOfArchive, TextFile, struck
from benethos_officina_server.shared.files import StoredFile
from benethos_officina_server.shared.records import Project

# An entry of an archive, and what it holds in pieces.
_Entries = AsyncIterator[tuple[ZipInfo, AsyncIterator[bytes]]]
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
    "The project has the repository `{name}`. Its files are in the folder"
    " `repository`, without their history. They are those of the commit"
    " `{commit}` of {day}{branch}."
)
_FETCHED: Final = (
    "That is the state when an agent fetched from the remote last. It can be older than"
    " what the remote has."
)
_SETTINGS: Final = (
    "`project.json` holds every setting of the project, in the form of the API of the"
    " server. Of the credential for its remote it says whether there is one and who set"
    " it."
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


def settings_of(project: Project, fields: dict[str, Any]) -> PartOfArchive:
    """Return the settings of a project as a file. ``fields`` is what the API sends."""

    async def files() -> AsyncIterator[TextFile]:
        text = json.dumps(struck(fields), ensure_ascii=False, indent=2)
        yield TextFile("project.json", project.created_at, f"{text}\n")

    return PartOfArchive("Settings", _SETTINGS, files())


def pack(
    project: Project,
    chosen: Placed,
    files: Files,
    packs: RepositoryPacks | None = None,
    repository: StoredPack | None = None,
    parts: Collection[PartOfArchive] = (),
) -> AsyncIterator[bytes]:
    """Return the whole project as an archive, in pieces.

    ``chosen`` has the files with their paths in the archive. No more than a part of a
    file or a piece of a text is held at a time.
    ``repository`` is what ``packs`` has of the repository, and ``parts`` go along as
    texts.

    A file that is removed meanwhile is still packed. Raise ``UnknownFileError`` when
    one is deleted for good, and ``PackGoneError`` when a new pack is asked for
    meanwhile. The archive then lacks its end with the list of its files.
    """
    return _archived(_of_project(project, chosen, files, packs, repository, parts))


def pack_results(newest: Sequence[StoredFile], files: Files) -> AsyncIterator[bytes]:
    """Return those of the files that are results as an archive, as ``pack`` does."""
    results = [file for file in newest if file.belongs_to == FileSide.RESULTS]
    placed = {f"{file.belongs_to}/{file.name}": file for file in results}
    return _archived(_of_files(placed, files))


async def _archived(entries: _Entries) -> AsyncIterator[bytes]:
    written = _Written()
    # It only writes, one piece after the other.
    with ZipFile(
        cast(IO[bytes], written), "w", ZIP_DEFLATED, compresslevel=1
    ) as archive:
        async for entry, content in entries:
            with archive.open(entry, "w") as packed:
                async for part in content:
                    # That takes some milliseconds. Whoever ends the download never
                    # finds a thread that still writes.
                    packed.write(part)
                    yield written.take()
    yield written.take()


async def _of_project(
    project: Project,
    chosen: Placed,
    files: Files,
    packs: RepositoryPacks | None,
    repository: StoredPack | None,
    parts: Collection[PartOfArchive],
) -> _Entries:
    text = strike_secrets(described(project, repository, parts))
    yield _entry("project.md", project.created_at), _in_bytes(text)
    async for entry in _of_files(chosen, files):
        yield entry
    for part in parts:
        async for file in part.files:
            yield _entry(file.path, file.time), _in_bytes(file.text)
    if packs is not None and repository is not None:
        pack = await packs.unpacked(repository)
        for packed in pack.files:
            yield _moved(packed), pack.content(packed)


async def _of_files(chosen: Placed, files: Files) -> _Entries:
    for path, file in chosen.items():
        yield _entry(path, file.saved_at, file.size), _content(file, files)


async def _in_bytes(text: str | AsyncIterator[str]) -> AsyncIterator[bytes]:
    if isinstance(text, str):
        yield text.encode()
        return
    async for piece in text:
        yield piece.encode()


async def _content(file: StoredFile, files: Files) -> AsyncIterator[bytes]:
    for number in range(1, parts_of(file.size) + 1):
        yield await files.part(file, number)


def described(
    project: Project,
    repository: StoredPack | None = None,
    parts: Collection[PartOfArchive] = (),
) -> str:
    """Return what a person entered about a project, as Markdown.

    ``repository`` is what the archive has of its repository, and ``parts`` are what
    goes along as texts.
    """
    said = [f"# {project.name}", project.description]
    if project.repository is not None:
        said += ["## Repository", *_about_repository(project, repository)]
    for part in parts:
        said += [f"## {part.name}", part.about]
    if project.links:
        links = [f"- {one['name']}: {one['address']}" for one in project.links]
        said += ["## Links", "\n".join(links)]
    if project.folders:
        folders = [f"- {name}" for name in project.folders]
        said += ["## Folders at the workers", "\n".join(folders)]
    if project.instructions:
        said += ["## Instructions", project.instructions]
    return "\n\n".join(one for one in said if one) + "\n"


def _about_repository(project: Project, pack: StoredPack | None) -> list[str]:
    if pack is None or pack.committed_at is None:
        return [_NO_REPOSITORY.format(name=project.repository)]
    parts = [
        _REPOSITORY.format(
            name=project.repository,
            commit=pack.commit,
            day=f"{times.of_this_machine(pack.committed_at):%Y-%m-%d}",
            branch=_named(pack),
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


def _named(pack: StoredPack) -> str:
    """Return which branch or tag a pack is of, as a part of a sentence."""
    if pack.wanted is not None and pack.wanted.kind == "tag":
        return f", which has the tag `{pack.wanted.name}`"
    return "" if pack.branch is None else f" on the branch `{pack.branch}`"


def _moved(packed: ZipInfo) -> ZipInfo:
    """Return the entry of a file of the repository, in the folder for it."""
    entry = ZipInfo(f"repository/{packed.filename}", packed.date_time)
    entry.compress_type, entry.file_size = ZIP_DEFLATED, packed.file_size
    # They say whether it is a link and whether it can be run, in the numbers of Unix.
    entry.create_system, entry.external_attr = 3, packed.external_attr
    return entry


def _entry(path: str, time: datetime, size: int = 0) -> ZipInfo:
    """Return the entry of a file, with the time at which it came."""
    entry = ZipInfo(path, times.of_this_machine(time).timetuple()[:6])
    entry.compress_type, entry.external_attr = ZIP_DEFLATED, _RIGHTS
    entry.file_size = size
    return entry

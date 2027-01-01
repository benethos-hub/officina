"""Look into the pack of a repository: a folder of it, and one of its files."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from benethos_officina_server.domain.projects.packs import (
    PackGoneError,
    RepositoryPacks,
    StoredPack,
)
from benethos_officina_server.domain.projects.unpacking import (
    Unpacking,
    UnsafePackError,
    is_link,
)

# So many entries of a folder are named. Of the others only their number is told.
MOST_ENTRIES: Final = 1_000


class UnknownPathError(Exception):
    """The pack that is ready has no such folder or file."""


@dataclass(frozen=True)
class FileInFolder:
    """A file of a repository, or a link."""

    name: str
    # In bytes.
    size: int
    # It holds only the path that it leads to.
    link: bool


@dataclass(frozen=True)
class Folder:
    """What lies right in a folder of a repository."""

    pack: StoredPack
    folders: tuple[str, ...]
    files: tuple[FileInFolder, ...]
    # How many entries are not named.
    more: int


@dataclass(frozen=True)
class OpenFile:
    """A file of a repository, or its whole pack, that is read piece by piece."""

    size: int
    content: AsyncIterator[bytes]


async def folder_of(
    packs: RepositoryPacks, project_id: UUID, path: str
) -> Folder | None:
    """Return a folder of the repository, or ``None`` when no pack is ready.

    An empty path stands for the top. Raise ``UnknownPathError`` or
    ``UnknownProjectError``.
    """
    found = await _ready(packs, project_id)
    if found is None:
        return None
    pack, unpacked = found
    before = f"{path}/" if path else ""
    folders, files = set(), []
    for file in unpacked.files:
        if not file.filename.startswith(before):
            continue
        name, below, _ = file.filename.removeprefix(before).partition("/")
        if below:
            folders.add(name)
        else:
            files.append(FileInFolder(name, file.file_size, is_link(file)))
    if path and not folders and not files:
        raise UnknownPathError(path)
    named = sorted(folders, key=_order)[:MOST_ENTRIES]
    files.sort(key=lambda file: _order(file.name))
    shown = files[: MOST_ENTRIES - len(named)]
    more = len(folders) + len(files) - len(named) - len(shown)
    return Folder(pack, tuple(named), tuple(shown), more)


async def file_of(
    packs: RepositoryPacks, project_id: UUID, path: str, commit: str
) -> OpenFile:
    """Return a file of the pack that is ready, when it holds this commit.

    Raise ``UnknownPathError``, also for a link, or ``UnknownProjectError``.
    ``PackGoneError`` can come while the file is read.
    """
    found = await _ready(packs, project_id)
    if found is None or found[0].commit != commit:
        raise UnknownPathError(path)
    unpacked = found[1]
    for file in unpacked.files:
        if file.filename == path and not is_link(file):
            content = unpacked.content(file)
            try:
                # Nothing is sent before the beginning is there.
                first = await anext(content, b"")
            except PackGoneError:
                break
            return OpenFile(file.file_size, _joined(first, content))
    raise UnknownPathError(path)


async def whole(
    packs: RepositoryPacks, project_id: UUID, commit: str
) -> tuple[StoredPack, OpenFile]:
    """Return the pack that is ready and what it holds, when it is of this commit.

    Raise ``PackGoneError``, also while it is read, or ``UnknownProjectError``.
    """
    pack = await packs.ready(project_id)
    if pack is None or pack.commit != commit:
        raise PackGoneError(commit)
    parts = packs.parts(pack)
    # Nothing is sent before the beginning is there.
    return pack, OpenFile(pack.size or 0, _joined(await anext(parts), parts))


async def _ready(
    packs: RepositoryPacks, project_id: UUID
) -> tuple[StoredPack, Unpacking] | None:
    pack = await packs.ready(project_id)
    if pack is None:
        return None
    try:
        return pack, await packs.unpacked(pack)
    except (PackGoneError, UnsafePackError):
        # It was deleted a moment ago. One that is not safe was refused when it came.
        return None


async def _joined(first: bytes, rest: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    yield first
    async for piece in rest:
        yield piece


def _order(name: str) -> tuple[str, str]:
    """Put names in the order of their letters, whether large or small."""
    return name.casefold(), name

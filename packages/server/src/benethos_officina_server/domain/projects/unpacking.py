"""Read the files of a packed repository out of the parts in which it is stored."""

from __future__ import annotations

import io
import os
import re
import stat
import struct
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Final, cast
from zipfile import BadZipFile, ZipExtFile, ZipFile, ZipInfo

from benethos_officina_common.messaging.files import FILE_PART

# Returns a part of a pack by its number. The first one is 1.
LoadPart = Callable[[int], Awaitable[bytes]]

# So many bytes are read and unpacked at a time.
_PIECE: Final = 256_000
# In front of each file stand its name and a field for more, with this limit together.
_LONGEST_HEAD: Final = 30 + 2 * 65_535
# A name with a control character, a backslash or a drive, or with a part that is empty
# or of dots and spaces alone. Windows cuts those off the end of a name.
_NOT_SAFE: Final = re.compile(r"[\x00-\x1f\x7f\\]|\A[A-Za-z]:|(?:\A|/)[. ]*(?:/|\Z)")
# What the module for archives raises when it cannot read the list of the files.
_UNREADABLE: Final = (BadZipFile, NotImplementedError, ValueError, struct.error)


class UnsafePackError(Exception):
    """A pack is no archive that can be read, or a name in it is not safe."""


class _NotHeldError(Exception):
    """A place of the pack was read whose part is not loaded."""

    def __init__(self, start: int, end: int) -> None:
        super().__init__(start, end)
        self.start, self.end = start, end


class _Parts(io.RawIOBase):
    """A pack as a file that can be read wherever its parts are loaded."""

    def __init__(self, size: int, load: LoadPart) -> None:
        super().__init__()
        self._size = size
        self._load = load
        self._held: dict[int, bytes] = {}
        self._at = 0

    async def hold(self, start: int, length: int) -> None:
        """Load what lies from ``start`` on, and let go of what lies before it."""
        first = start // FILE_PART + 1
        last = (min(start + length, self._size) - 1) // FILE_PART + 1
        self._held = {
            number: part for number, part in self._held.items() if number >= first
        }
        for number in range(first, last + 1):
            if number not in self._held:
                self._held[number] = await self._load(number)

    def let_go(self) -> None:
        self._held = {}

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        place = offset + {os.SEEK_CUR: self._at, os.SEEK_END: self._size}.get(whence, 0)
        if place < 0:
            raise OSError("the pack has no such place")
        self._at = place
        return place

    def read(self, size: int | None = -1) -> bytes:
        start, end = self._at, self._size
        if size is not None and size >= 0:
            end = min(start + size, end)
        found = []
        while self._at < end:
            before, inside = divmod(self._at, FILE_PART)
            if before + 1 not in self._held:
                self._at = start
                raise _NotHeldError(start, end)
            found.append(self._held[before + 1][inside : inside + end - self._at])
            self._at += len(found[-1])
        return b"".join(found)


class Unpacking:
    """The files of a pack. No more than two of its parts are held at a time."""

    def __init__(self, parts: _Parts, archive: ZipFile) -> None:
        self._parts = parts
        self._archive = archive
        # As they lie in the pack, so that each part is loaded once.
        self.files: Sequence[ZipInfo] = sorted(
            archive.infolist(), key=lambda file: file.header_offset
        )

    async def content(self, file: ZipInfo) -> AsyncIterator[bytes]:
        """Return what a file holds, in pieces."""
        await self._parts.hold(file.header_offset, _LONGEST_HEAD)
        with cast(ZipExtFile, self._archive.open(file)) as packed:
            while True:
                await self._parts.hold(self._parts.tell(), _PIECE)
                piece = packed.read1(_PIECE)
                if not piece:
                    return
                yield piece


async def unpacking(size: int, load: LoadPart) -> Unpacking:
    """Read the list of the files of a pack. It stands at the end.

    Raise ``UnsafePackError`` when it cannot be read, or when a file would not land in
    the folder that the pack is unpacked in.
    """
    parts = _Parts(size, load)
    while True:
        try:
            archive = ZipFile(parts)
            break
        except _NotHeldError as missing:
            await parts.hold(missing.start, missing.end - missing.start)
        except _UNREADABLE as error:
            raise UnsafePackError("no archive that can be read") from error
    parts.let_go()
    _check([file.orig_filename for file in archive.infolist()])
    return Unpacking(parts, archive)


def is_link(file: ZipInfo) -> bool:
    """Say whether an entry is a link. The mode of Unix says so."""
    return stat.S_ISLNK(file.external_attr >> 16)


def _check(names: Sequence[str]) -> None:
    """Refuse names that are not safe. A file below a link could land anywhere."""
    known = set(names)
    if len(known) < len(names):
        raise UnsafePackError("a name stands there twice")
    if any(_NOT_SAFE.search(name) for name in names):
        raise UnsafePackError("a name leads somewhere else")
    if not known.isdisjoint(_folders_of(names)):
        raise UnsafePackError("a file lies below another one")


def _folders_of(names: Sequence[str]) -> set[str]:
    """Return every folder in which one of the files lies, with those above it."""
    found: set[str] = set()
    for name in names:
        above = name.rpartition("/")[0]
        # What lies above a folder that is known is known too.
        while above and above not in found:
            found.add(above)
            above = above.rpartition("/")[0]
    return found

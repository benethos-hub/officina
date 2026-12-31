"""Pack the files of one commit into a zip, for a person who takes them along.

The files come from the store of Git as they are. No setting and no attribute of the
repository has a say, so no filter and no hook runs. Nothing of the history goes along.
"""

from __future__ import annotations

import posixpath
import re
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO, Final
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from benethos_officina_common.messaging.packs import LeftOut, WhatIsLeftOut
from benethos_officina_common.texts import cut_name
from benethos_officina_worker.copies.git import GitError, Objects, OnMachine

# How large the files may be together. The machine of a person unpacks them.
MOST_UNPACKED: Final = 2_000_000_000
# How Git marks what is neither a plain file nor one that can be run.
_LINK: Final = "120000"
_REPOSITORY: Final = "160000"
_RUNS: Final = "100755"
# No longer path is of use to a link.
_LONGEST_LINK: Final = 1_000
_CHUNK: Final = 1_000_000
# What an archive can say about the time of a file.
_FIRST_YEAR, _LAST_YEAR = 1980, 2107
# What Git counts the seconds from, and the last day that has a date.
_FIRST_TIME: Final = datetime(1970, 1, 1, tzinfo=UTC)
_LAST_TIME: Final = datetime(9999, 12, 31, tzinfo=UTC)
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f\\]")
_DRIVE: Final = re.compile(r"[A-Za-z]:")
# The second one is the short name that Windows gives the same folder.
_GIT: Final = frozenset({".git", "git~1"})


class TooLargeError(Exception):
    """The files or the archive would be larger than they may be."""


@dataclass(frozen=True)
class Packed:
    """What went into an archive."""

    size: int
    # When the commit was made.
    committed_at: datetime
    left_out: tuple[LeftOut, ...]


@dataclass(frozen=True)
class _File:
    path: str
    mode: str
    name: str
    size: int


def pack(repository: OnMachine, commit: str, target: IO[bytes], most: int) -> Packed:
    """Write the files of a commit into ``target``, in at most ``most`` bytes.

    The same commit gives the same bytes. Raise ``GitError`` or ``TooLargeError``.
    """
    files, left_out = _files_of(repository, commit)
    if sum(one.size for one in files) > MOST_UNPACKED:
        raise TooLargeError
    time = _time_of(repository, commit)
    with repository.objects() as objects, ZipFile(target, "w", ZIP_DEFLATED) as made:
        for file in files:
            if file.mode == _LINK and not _stays_inside(file, objects):
                left_out.append(_left_out(file.path, "link"))
                continue
            with made.open(_entry(file, time), "w") as entry:
                for chunk in objects.read(file.name, _CHUNK):
                    entry.write(chunk)
                    if target.tell() > most:
                        raise TooLargeError
    # The list of the files stands at the end.
    if target.tell() > most:
        raise TooLargeError
    return Packed(target.tell(), time, tuple(left_out))


def _files_of(repository: OnMachine, commit: str) -> tuple[list[_File], list[LeftOut]]:
    """Return the files of a commit, and what is left out without a look into it."""
    with tempfile.TemporaryDirectory() as folder:
        listed = Path(folder) / "files"
        # With zeros between them the names stand as they are.
        repository.git(
            "ls-tree", "-r", "-l", "-z", "--full-tree", commit, target=listed
        )
        lines = listed.read_bytes().split(b"\0")[:-1]
    found = [_file_in(line) for line in lines]
    return (
        [one for one in found if isinstance(one, _File)],
        [one for one in found if isinstance(one, LeftOut)],
    )


def _file_in(line: bytes) -> _File | LeftOut:
    about, _, path = line.partition(b"\t")
    mode, _, name, size = about.decode().split()
    if mode != _REPOSITORY and not size.isdecimal():
        # The store lacks the file, and Git says so in place of the size.
        raise GitError("ls-tree")
    written = path.decode(errors="replace")
    if mode == _REPOSITORY:
        return _left_out(written, "repository")
    if written.encode() != path or not _is_safe(written):
        return _left_out(written, "unsafe_name")
    return _File(written, mode, name, int(size))


def _left_out(path: str, what: WhatIsLeftOut) -> LeftOut:
    return LeftOut(path=cut_name(path), what=what)


def _is_safe(path: str) -> bool:
    """Say whether a file with this path lands below the folder that it is unpacked in.

    A folder ``.git`` in it could name programs that Git runs there.
    """
    if _CONTROL.search(path) or _DRIVE.match(path):
        return False
    # Windows cuts these characters off the end of a name, and what begins with a colon
    # names a part of the same folder.
    parts = [part.lower().partition(":")[0].rstrip(". ") for part in path.split("/")]
    return "" not in parts and not _GIT.intersection(parts)


def _stays_inside(link: _File, objects: Objects) -> bool:
    """Say whether a link leads to a place in the repository."""
    if link.size > _LONGEST_LINK:
        return False
    try:
        leads_to = b"".join(objects.read(link.name, _CHUNK)).decode()
    except UnicodeDecodeError:
        return False
    if _DRIVE.match(leads_to):
        return False
    parts = leads_to.split("/")
    while parts and parts[0] in ("..", "."):
        del parts[0]
    # Behind the name of a folder two dots could leave another place than it seems, when
    # that folder is a link itself.
    if ".." in parts:
        return False
    place = posixpath.normpath(
        posixpath.join(posixpath.dirname(link.path), leads_to or "/")
    )
    return place == "." or _is_safe(place)


def _entry(file: _File, time: datetime) -> ZipInfo:
    # An archive cannot say another year.
    year = min(max(time.year, _FIRST_YEAR), _LAST_YEAR)
    entry = ZipInfo(file.path, (year, *time.timetuple()[1:6]))
    entry.compress_type = ZIP_DEFLATED
    entry.file_size = file.size
    # The numbers of Unix, on every machine that packs.
    entry.create_system = 3
    mode = {_LINK: 0o120777, _RUNS: 0o100755}.get(file.mode, 0o100644)
    entry.external_attr = mode << 16
    return entry


def _time_of(repository: OnMachine, commit: str) -> datetime:
    said = repository.git("show", "--no-patch", "--format=%ct", commit)
    # A commit can name any number, also one that is no time.
    seconds = min(int(said), int((_LAST_TIME - _FIRST_TIME).total_seconds()))
    return _FIRST_TIME + timedelta(seconds=seconds)

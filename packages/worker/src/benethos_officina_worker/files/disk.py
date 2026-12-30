"""Keep the files of a project in a folder of the machine.

The folder is made for a person who opens it. The first version of a file has its plain
name, and a later one has its number behind the name, as in ``fees (2).csv``. No name of
a file holds a space, so the two never look alike.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.messaging.files import MAX_FILE
from benethos_officina_common.texts import is_file_name

_VERSION: Final = re.compile(r"(.+?)(?: \(([2-9]|[1-9]\d+)\))?(\.[^.]+)")
# A file while it is written. No name of a file begins with a dot.
_UNFINISHED: Final = ".saving-"
# In seconds. A worker that was lost leaves such a file behind.
_LEFT_BEHIND: Final = 3600


class DiskError(Exception):
    """A file cannot be saved on the disk or read from it. The text says why."""


class NewerOnDiskError(DiskError):
    """Somebody saved a newer version than the one that a file was made from."""


@dataclass(frozen=True)
class FileOnDisk:
    """One version of a file."""

    name: str
    version: int
    size: int
    saved_at: datetime


class Disk:
    """The folder that holds a folder for the files of each project.

    Every worker needs the same one.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def of(self, folder: str, project_id: UUID) -> FilesOnDisk:
        """Return the files of a project, whose folder is made when it is missing.

        One that ends with the id of the project is taken, also when the project had
        another name then. Raise ``DiskError``.
        """
        with _said():
            for one in sorted(self._folder.iterdir()):
                if one.name.endswith(f"_{project_id}") and _is_folder(one):
                    return FilesOnDisk(one)
            path = self._folder / folder
            path.mkdir(exist_ok=True)
            if not _is_folder(path):
                # It would lead out of the folder of all files.
                raise DiskError(
                    "A link lies where the folder of the project should be."
                )
        return FilesOnDisk(path)


class FilesOnDisk:
    """The files of one project."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def newest(self) -> list[FileOnDisk]:
        """Return the newest version of each file, in the order of the names."""
        with _said():
            found = sorted(self._every(), key=lambda one: (one.name, one.version))
        return list({one.name: one for one in found}.values())

    def read(self, name: str, version: int | None = None) -> tuple[int, bytes]:
        """Return the number and the content of a version of a file, or of the newest.

        Raise ``DiskError``.
        """
        with _said():
            found = {one.version: one for one in self._every() if one.name == name}
            if not found or (version or max(found)) not in found:
                which = "" if version is None else f"version {version} of "
                raise DiskError(f"The project has no {which}file {name}.")
            file = found[version or max(found)]
            if file.size > MAX_FILE:
                most = MAX_FILE // 1_000_000
                raise DiskError(f"The file {name} has more than {most} megabytes.")
            return file.version, self._path(name, file.version).read_bytes()

    def save(self, name: str, content: bytes, made_from: int | None = None) -> int:
        """Save the next version of a file and return its number.

        Two workers that save at once get two numbers. Nobody sees half a file. Raise
        ``DiskError``. A file that was made from a version is saved only right behind
        that one, or it raises ``NewerOnDiskError``.
        """
        with _said():
            self._remove_what_was_left()
            version = self._next_version(name)
            unfinished = self._folder / f"{_UNFINISHED}{uuid4()}"
            try:
                unfinished.write_bytes(content)
                while True:
                    if made_from is not None and version != made_from + 1:
                        raise NewerOnDiskError(f"There is a newer version of {name}.")
                    try:
                        # Unlike a move it never takes the place of another file.
                        os.link(unfinished, self._path(name, version))
                        return version
                    except FileExistsError:
                        version += 1
            finally:
                unfinished.unlink(missing_ok=True)

    def remove(self, name: str, version: int) -> None:
        """Remove a version that was just saved and that the server did not take."""
        with _said():
            self._path(name, version).unlink(missing_ok=True)

    def _next_version(self, name: str) -> int:
        last = 0
        for one in self._every():
            if one.name == name:
                last = max(last, one.version)
            elif one.name.casefold() == name.casefold():
                # On some disks the two would be one file.
                raise DiskError(
                    f"The project has the file {one.name}. A name that differs in"
                    " small and large letters alone is not possible."
                )
        return last + 1

    def _every(self) -> Iterator[FileOnDisk]:
        """Return every version of every file. What has another name is left out."""
        with os.scandir(self._folder) as entries:
            for entry in entries:
                found = _VERSION.fullmatch(entry.name)
                # A link could lead anywhere.
                if found is None or not entry.is_file(follow_symlinks=False):
                    continue
                name = f"{found[1]}{found[3]}"
                if not is_file_name(name):
                    continue
                try:
                    state = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue  # It was removed at this moment.
                saved_at = datetime.fromtimestamp(state.st_mtime, UTC)
                yield FileOnDisk(name, int(found[2] or 1), state.st_size, saved_at)

    def _path(self, name: str, version: int) -> Path:
        """Return where a version lies. A name leads to no other folder."""
        if not is_file_name(name):
            raise DiskError(f"The name {name!r} is not one word with an ending.")
        if version == 1:
            return self._folder / name
        path = Path(name)
        return self._folder / f"{path.stem} ({version}){path.suffix}"

    def _remove_what_was_left(self) -> None:
        for one in self._folder.glob(f"{_UNFINISHED}*"):
            # Another worker can finish its file at this moment.
            with suppress(FileNotFoundError):
                if time.time() - one.stat().st_mtime > _LEFT_BEHIND:
                    one.unlink()


@contextmanager
def _said() -> Iterator[None]:
    """Say what the disk refused, without the path."""
    try:
        yield
    except OSError as error:
        # The text of the error itself is in the language of the machine.
        reason = (
            type(error).__name__ if error.errno is None else os.strerror(error.errno)
        )
        raise DiskError(f"The disk with the files cannot be used: {reason}.") from None


def _is_folder(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()

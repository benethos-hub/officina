"""Opens what lies below a folder without following a link.

A command that an agent left running can put a link in the place of a folder at any
moment, also between the look at a path and its use. So the folders of a path are
opened one after the other, each from the one above it, and a link among them is
refused. The path has to be resolved before. A link that stays inside goes on working.

The folder that holds the first one is out of reach for a command. The first one, such
as a part of a workplace, is not.
"""

from __future__ import annotations

import errno
import os
import shutil
import stat
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import BinaryIO, NamedTuple, TypeAlias


class PathChangedError(OSError):
    """A link turned up in a path that had none before."""

    def __str__(self) -> str:
        return "The path changed while it was opened."


class NotPlainError(OSError):
    """Something else than a file or a folder has this name, such as a pipe."""


class Entry(NamedTuple):
    """A name in a folder. The state is missing when it cannot be read."""

    name: str
    state: os.stat_result | None
    is_link: bool


def root_of(directory: Path) -> Path:
    """Return the place of a folder. A link in the place of the folder stays one."""
    return directory.parent.resolve() / directory.name


def open_to_read(root: Path, file: Path) -> BinaryIO:
    """Open a file. Raise ``IsADirectoryError`` for a folder."""
    with _above(root, file) as (folder, name):
        return _plain(_open(folder, name, os.O_RDONLY), "rb")


def write(root: Path, file: Path, content: bytes, *, runs: bool = False) -> bool:
    """Write a file and make the folders that are missing. Say whether it was there.

    With ``runs`` a new file can be run as a program.
    """
    with _above(root, file, make=True) as (folder, name):
        try:
            opened, known = _open(folder, name, os.O_WRONLY), True
        except FileNotFoundError:
            new = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            opened, known = _open(folder, name, new, 0o777 if runs else 0o666), False
        with _plain(opened, "wb") as writer:
            # Not before it is known to be a plain file.
            writer.truncate(0)
            writer.write(content)
    return known


def remove(root: Path, file: Path) -> None:
    """Remove a file. A link in its place goes, and not what it leads to."""
    with _above(root, file) as (folder, name):
        _remove(folder, name)


def remove_whole(root: Path, folder: Path) -> None:
    """Remove a folder with all that is in it. A link in its place goes alone.

    One that is not there does no harm.
    """
    with _above(root, folder) as (above, name), suppress(FileNotFoundError):
        state = _state(above, name)
        if stat.S_ISDIR(state.st_mode) and not _is_link(above, name, state):
            _remove_tree(above, name)
        else:
            _remove(above, name)


def move(root: Path, place: Path, target: Path) -> None:
    """Move a file or a folder to a name that is free. A link moves as it is."""
    with (
        _above(root, place) as (folder, name),
        _above(root, target) as (other, new_name),
    ):
        _move(folder, name, other, new_name)


def state_of(root: Path, place: Path) -> os.stat_result:
    """Return the state of a file or a folder."""
    if place == root:
        return root.lstat()
    with _above(root, place) as (folder, name):
        return _state(folder, name)


def entries_of(root: Path, folder: Path, most: int) -> tuple[list[Entry], int]:
    """Return the first entries of a folder in the order of their names, and how many
    it has.
    """
    with _folder(root, folder.relative_to(root).parts) as opened:
        names = sorted(os.listdir(opened))
        return [_entry(opened, name) for name in names[:most]], len(names)


def _entry(folder: _Opened, name: str) -> Entry:
    try:
        state = _state(folder, name)
    except OSError:
        return Entry(name, None, is_link=False)
    return Entry(name, state, _is_link(folder, name, state))


@contextmanager
def _above(
    root: Path, place: Path, *, make: bool = False
) -> Iterator[tuple[_Opened, str]]:
    """Open the folder that holds a place, and give the name of the place in it."""
    *folders, name = place.relative_to(root).parts or ("",)
    if not name:
        raise IsADirectoryError(errno.EISDIR, "a folder")
    with _folder(root, folders, make=make) as opened:
        yield opened, name


def _plain(opened: int, mode: str) -> BinaryIO:
    """Return an open file, or close it and refuse what is no plain file."""
    try:
        kind = os.fstat(opened).st_mode
        if stat.S_ISDIR(kind):
            raise IsADirectoryError(errno.EISDIR, "a folder")
        if not stat.S_ISREG(kind):
            raise NotPlainError(errno.EINVAL, "no plain file")
        return os.fdopen(opened, mode)  # type: ignore[return-value]
    except BaseException:
        os.close(opened)
        raise


if sys.platform == "win32":
    # Windows opens nothing from a folder that is open already. No command runs on a
    # worker there, so nothing changes a path in between.
    _Opened: TypeAlias = Path

    @contextmanager
    def _folder(
        root: Path, parts: Sequence[str], *, make: bool = False
    ) -> Iterator[_Opened]:
        folder = root.joinpath(*parts)
        if make:
            folder.mkdir(parents=True, exist_ok=True)
        yield folder

    def _open(folder: _Opened, name: str, how: int, rights: int = 0o666) -> int:
        if (folder / name).is_dir():
            raise IsADirectoryError(errno.EISDIR, "a folder")
        return os.open(folder / name, how | os.O_BINARY, rights)

    def _state(folder: _Opened, name: str) -> os.stat_result:
        return (folder / name).lstat()

    def _remove(folder: _Opened, name: str) -> None:
        (folder / name).unlink()

    def _remove_tree(folder: _Opened, name: str) -> None:
        shutil.rmtree(folder / name)

    def _move(folder: _Opened, name: str, other: _Opened, new_name: str) -> None:
        (folder / name).rename(other / new_name)

    def _is_link(folder: _Opened, name: str, state: os.stat_result) -> bool:
        junction = state.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
        return stat.S_ISLNK(state.st_mode) or junction

    def files_below(
        root: Path, leaves_out: Callable[[str], bool]
    ) -> Iterator[tuple[Path, os.stat_result]]:
        """Return the plain files below a folder, each with its path from there.

        What has a name that ``leaves_out`` accepts is passed over.
        """
        for folder, folders, names in os.walk(root):
            folders[:] = [one for one in folders if not leaves_out(one)]
            for name in (one for one in names if not leaves_out(one)):
                file = Path(folder) / name
                try:
                    state = file.lstat()
                except OSError:
                    continue
                if stat.S_ISREG(state.st_mode):
                    yield file.relative_to(root), state

else:
    _Opened: TypeAlias = int

    _ONLY_FOLDERS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    @contextmanager
    def _folder(
        root: Path, parts: Sequence[str], *, make: bool = False
    ) -> Iterator[_Opened]:
        opened = _step(None, str(root))
        try:
            for part in parts:
                above = opened
                try:
                    opened = _step(above, part, make=make)
                finally:
                    # After a failure the last line closes it.
                    if opened != above:
                        os.close(above)
            yield opened
        finally:
            os.close(opened)

    def _step(above: _Opened | None, part: str, *, make: bool = False) -> _Opened:
        """Open a folder from the one above it."""
        try:
            return os.open(part, _ONLY_FOLDERS, dir_fd=above)
        except FileNotFoundError:
            if not make:
                raise
        except OSError as error:
            raise _reason(above, part, error) from None
        # Another one can be faster. What it made is looked at like any other.
        with suppress(FileExistsError):
            os.mkdir(part, dir_fd=above)
        return _step(above, part)

    def _open(folder: _Opened, name: str, how: int, rights: int = 0o666) -> int:
        # A pipe would hold the worker until somebody opens its other end.
        how |= os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            return os.open(name, how, rights, dir_fd=folder)
        except OSError as error:
            raise _reason(folder, name, error) from None

    def _reason(above: _Opened | None, name: str, error: OSError) -> OSError:
        """Tell a link from what else can stand in the way."""
        if error.errno == errno.ELOOP:
            return PathChangedError(*error.args)
        if error.errno == errno.ENOTDIR:
            try:
                state = os.stat(name, dir_fd=above, follow_symlinks=False)
            except OSError:
                return error
            if not stat.S_ISREG(state.st_mode):
                return PathChangedError(*error.args)
        if error.errno == errno.ENXIO:
            return NotPlainError(*error.args)
        return error

    def _state(folder: _Opened, name: str) -> os.stat_result:
        return os.stat(name, dir_fd=folder, follow_symlinks=False)

    def _remove(folder: _Opened, name: str) -> None:
        os.unlink(name, dir_fd=folder)

    def _remove_tree(folder: _Opened, name: str) -> None:
        # It opens each folder from the one above it and follows no link.
        shutil.rmtree(name, dir_fd=folder)

    def _move(folder: _Opened, name: str, other: _Opened, new_name: str) -> None:
        os.rename(name, new_name, src_dir_fd=folder, dst_dir_fd=other)

    def _is_link(folder: _Opened, name: str, state: os.stat_result) -> bool:
        return stat.S_ISLNK(state.st_mode)

    def files_below(
        root: Path, leaves_out: Callable[[str], bool]
    ) -> Iterator[tuple[Path, os.stat_result]]:
        """Return the plain files below a folder, each with its path from there.

        What has a name that ``leaves_out`` accepts is passed over.
        """
        for folder, folders, names, opened in os.fwalk(root):
            folders[:] = [one for one in folders if not leaves_out(one)]
            for name in (one for one in names if not leaves_out(one)):
                try:
                    state = _state(opened, name)
                except OSError:
                    continue
                if stat.S_ISREG(state.st_mode):
                    yield (Path(folder) / name).relative_to(root), state

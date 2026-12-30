"""The tools for the files and folders of the working directory."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Iterable, Iterator
from contextlib import suppress
from io import StringIO, TextIOWrapper
from pathlib import Path, PurePosixPath, PureWindowsPath
from stat import S_ISDIR, S_ISREG
from typing import TextIO

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.console import Papers
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_worker.shared.below import (
    Entry,
    NotPlainError,
    PathChangedError,
    entries_of,
    open_to_read,
    root_of,
    state_of,
)
from benethos_officina_worker.shared.folders import FolderError
from benethos_officina_worker.shared.parts import PartGoneError, Place
from benethos_officina_worker.tools.parts import numbered_part
from benethos_officina_worker.tools.surroundings import Context

# The most names in the list of one folder.
MAX_ENTRIES = 500
# The room for the lines in one answer. The rest is for the notes at its end.
_ROOM = MAX_TEXT - 200


_NO_PAPER = (
    "{path} is none of the papers that you may read. List the working directory to see"
    " them."
)


class FileRefusedError(Exception):
    """A file is not read. The text says why, in words for the model."""


class FileMissingError(FileRefusedError):
    """There is no such file."""


async def read_file(
    context: Context,
    path: str,
    first_line: int = 1,
    most_lines: int | None = None,
    place: str | None = None,
) -> str:
    """Read a text file, whole or in parts.

    Each line begins with its number and a tab. One answer holds a limited number
    of characters. When the file goes on, the end of the answer says at which line.

    Args:
        path: The path of the file, relative to the working directory or to the place.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
        place: The part of your workplace or the folder of the project in which the
            path begins. Without it that is the working directory.
    """
    try:
        directory = await _directory_to_read(context, place, path)
        # A large file takes a while. The worker does other things meanwhile.
        return await asyncio.to_thread(
            read_text,
            directory,
            path,
            first_line,
            most_lines,
            papers=context.deps.papers,
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def list_folder(
    context: Context, path: str = ".", place: str | None = None
) -> str:
    """List the files and folders in a folder.

    The name of a folder ends with a slash. After the name of a file stands its
    size in bytes, in parentheses.

    Args:
        path: The path of the folder, relative to the working directory or to the place.
        place: The part of your workplace or the folder of the project in which the
            path begins. Without it that is the working directory.
    """
    try:
        directory = await _directory_to_read(context, place, path)
        return names_in(directory, path, context.deps.papers)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


def directory_of(context: Context, place: Place | None, path: str = "") -> Path:
    """Return the folder that a path may not leave, or raise ``FileRefusedError``."""
    try:
        return context.deps.directory(place, path)
    except PartGoneError as error:
        raise FileRefusedError(str(error)) from None


async def _directory_to_read(context: Context, place: str | None, path: str) -> Path:
    try:
        return await context.deps.directory_to_read(place, path)
    except (PartGoneError, FolderError) as error:
        raise FileRefusedError(str(error)) from None


def read_text(
    directory: Path,
    path: str,
    first_line: int = 1,
    most_lines: int | None = None,
    *,
    papers: Papers | None = None,
) -> str:
    """Return lines of a file below a directory, in at most ``MAX_TEXT`` characters.

    With ``papers`` nothing else is read than these files and folders.
    """
    file = inside(directory, path)
    if not _is_below(file, _roots(directory, papers)):
        raise FileRefusedError(_NO_PAPER.format(path=path))
    try:
        with (
            open_to_read(root_of(directory), file) as opened,
            TextIOWrapper(opened, encoding="utf-8") as text,
        ):
            return numbered_text(_lines(text), path, first_line, most_lines)
    except UnicodeDecodeError:
        raise FileRefusedError(f"{path} is no text in UTF-8.") from None
    except OSError as error:
        raise refusal(error, path) from None


def refusal(error: OSError, path: str) -> FileRefusedError:
    """Say in words for the model why a file cannot be read."""
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        return FileMissingError(f"There is no file {path}.")
    return refusal_of_any(error, path, "read")


def refusal_of_any(error: OSError, path: str, use: str) -> FileRefusedError:
    """Say what stands in the way of every use of a file."""
    if isinstance(error, PathChangedError):
        return FileRefusedError(str(error))
    if isinstance(error, IsADirectoryError):
        return FileRefusedError(f"{path} is a folder. Name a file.")
    if isinstance(error, NotPlainError):
        return FileRefusedError(f"{path} is no plain file.")
    return FileRefusedError(f"{path} cannot be {use}.")


def piece_of(
    content: bytes, name: str, first_line: int, most_lines: int | None
) -> str | None:
    """Return the lines of a file as an agent reads them, or ``None`` for no text."""
    try:
        text = content.decode()
    except UnicodeDecodeError:
        return None
    return piece_of_text(text, name, first_line, most_lines)


def piece_of_text(text: str, name: str, first_line: int, most_lines: int | None) -> str:
    lines = (line.removesuffix("\n") for line in StringIO(text, newline=None))
    try:
        return numbered_text(lines, name, first_line, most_lines)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


def numbered_text(
    lines: Iterable[str], name: str, first_line: int, most_lines: int | None
) -> str:
    """Return lines of a file with their numbers, in at most ``MAX_TEXT`` characters.

    Raise ``FileRefusedError`` when it has no such line.
    """
    if first_line < 1 or (most_lines is not None and most_lines < 1):
        raise FileRefusedError("Lines are counted from 1. Read at least one line.")
    part = numbered_part(lines, first_line, most_lines, _ROOM, "file")
    if not part.shown and first_line == 1:
        return "The file is empty."
    if not part.shown:
        raise FileRefusedError(
            f"There is no line {first_line}. The last line of {name} is {part.total}."
        )
    return "\n".join(part.shown + part.notes)


def _lines(opened: TextIO) -> Iterator[str]:
    """Return each line without its end. Of a longer one only the start is kept."""
    while piece := opened.readline(_ROOM):
        line = piece.removesuffix("\n")
        while piece and not piece.endswith("\n"):
            piece = opened.readline(_ROOM)
        yield line


def names_in(directory: Path, path: str, papers: Papers | None = None) -> str:
    """Return the names in a folder, one in a line, and the size of each file.

    With ``papers`` the working directory holds these files and folders alone.
    """
    folder, root = inside(directory, path), root_of(directory)
    roots = _roots(directory, papers)
    if papers is not None and folder == root and folder not in roots:
        return _names_of(directory, papers)
    if not _is_below(folder, roots):
        raise FileRefusedError(_NO_PAPER.format(path=path))
    try:
        entries, total = entries_of(root, folder, MAX_ENTRIES)
    except PathChangedError as error:
        raise FileRefusedError(str(error)) from None
    except FileNotFoundError:
        raise FileRefusedError(f"There is no folder {path}.") from None
    except NotADirectoryError:
        raise FileRefusedError(f"{path} is a file. Name a folder.") from None
    except OSError:
        raise FileRefusedError(f"{path} cannot be read.") from None
    if not entries:
        return "The folder is empty."
    lines = [_line(entry, folder, root, roots) for entry in entries]
    if total > MAX_ENTRIES:
        lines.append(f"[{total - MAX_ENTRIES} more are not shown.]")
    return "\n".join(lines)


def _names_of(directory: Path, papers: Papers) -> str:
    """Return the papers as they were named, one in a line."""
    lines = []
    for paper in papers:
        try:
            state = state_of(root_of(directory), inside(directory, paper))
        except (FileRefusedError, OSError):
            continue
        if S_ISDIR(state.st_mode) or S_ISREG(state.st_mode):
            lines.append(_named(paper, state))
    return "\n".join(lines) or "None of the papers of the project is there."


def _roots(directory: Path, papers: Papers | None) -> list[Path]:
    """Return the places below which an agent reads."""
    if papers is None:
        return [root_of(directory)]
    roots = []
    for paper in papers:
        # A paper can be a link that leads outside.
        with suppress(FileRefusedError):
            roots.append(inside(directory, paper))
    return roots


def _is_below(place: Path, roots: Iterable[Path]) -> bool:
    return any(place.is_relative_to(root) for root in roots)


def _line(entry: Entry, folder: Path, root: Path, roots: list[Path]) -> str:
    """Name an entry of a folder. A link says what it leads to."""
    state = entry.state
    if entry.is_link:
        try:
            place = (folder / entry.name).resolve()
            # One that leads outside says nothing about what is there.
            state = state_of(root, place) if _is_below(place, roots) else None
        except OSError:
            state = None
    return entry.name if state is None else _named(entry.name, state)


def _named(name: str, state: os.stat_result) -> str:
    """Return a folder with a slash, or a file with its size."""
    return f"{name}/" if S_ISDIR(state.st_mode) else f"{name} ({state.st_size} bytes)"


def inside(directory: Path, path: str) -> Path:
    """Resolve a path and refuse it when it leaves the directory.

    A command can change the path right after. Open it with ``shared.below`` alone.
    """
    if "\0" in path:
        raise FileRefusedError("The path is not valid.")
    windows = PureWindowsPath(path)
    # A path of the other system is refused too, so the answer does not
    # depend on where the agent runs.
    if windows.drive or windows.root or PurePosixPath(path).is_absolute():
        raise FileRefusedError(
            "The path is absolute. Give a path inside the working directory."
        )
    root = root_of(directory)
    try:
        # Follows links, so a link that points outside is seen as such.
        file = (root / path).resolve()
    except (OSError, ValueError):
        raise FileRefusedError("The path is not valid.") from None
    if not file.is_relative_to(root):
        raise FileRefusedError(f"{path} is outside the working directory.")
    return file

"""The tools for the files and folders of the working directory."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TextIO

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.tools.surroundings import Context
from agent_xt_common.texts import MAX_TEXT

# The most names in the list of one folder.
MAX_ENTRIES = 500
# The room for the lines in one answer. The rest is for the notes at its end.
_ROOM = MAX_TEXT - 200


class FileRefusedError(Exception):
    """A file is not read. The text says why, in words for the model."""


async def read_file(
    context: Context, path: str, first_line: int = 1, most_lines: int | None = None
) -> str:
    """Read a text file of the working directory, whole or in parts.

    Each line begins with its number and a tab. One answer holds a limited number
    of characters. When the file goes on, the end of the answer says at which line.

    Args:
        path: The path of the file, relative to the working directory.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
    """
    try:
        # A large file takes a while. The worker does other things meanwhile.
        return await asyncio.to_thread(
            read_text, context.deps.directory, path, first_line, most_lines
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def list_folder(context: Context, path: str = ".") -> str:
    """List the files and folders in a folder of the working directory.

    The name of a folder ends with a slash. After the name of a file stands its
    size in bytes, in parentheses.

    Args:
        path: The path of the folder, relative to the working directory.
    """
    try:
        return names_in(context.deps.directory, path)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


def read_text(
    directory: Path, path: str, first_line: int = 1, most_lines: int | None = None
) -> str:
    """Return lines of a file below a directory, in at most ``MAX_TEXT`` characters."""
    if first_line < 1 or (most_lines is not None and most_lines < 1):
        raise FileRefusedError("Lines are counted from 1. Read at least one line.")
    file = _inside(directory, path)
    if file.is_dir():
        raise FileRefusedError(f"{path} is a folder. Name a file.")
    if not file.is_file():
        raise FileRefusedError(f"There is no file {path}.")
    try:
        with file.open(encoding="utf-8") as opened:
            shown, notes, total = _part(opened, first_line, most_lines)
    except UnicodeDecodeError:
        raise FileRefusedError(f"{path} is no text file.") from None
    except OSError:
        raise FileRefusedError(f"{path} cannot be read.") from None
    if not shown and first_line == 1:
        return "The file is empty."
    if not shown:
        raise FileRefusedError(
            f"There is no line {first_line}. The last line of {path} is {total}."
        )
    return "\n".join(shown + notes)


def _part(
    opened: TextIO, first_line: int, most_lines: int | None
) -> tuple[list[str], list[str], int]:
    """Return the numbered lines that fit, notes for the model and the last number.

    The whole file is read, but only the part that is returned is kept.
    """
    shown: list[str] = []
    notes: list[str] = []
    size = total = 0
    goes_on_at = None
    for total, line in enumerate(_lines(opened), 1):
        if total < first_line or goes_on_at is not None:
            continue
        text = f"{total}\t{line}"
        if len(shown) == most_lines or (shown and size + len(text) > _ROOM):
            goes_on_at = total
            continue
        if len(text) > _ROOM:
            text = text[:_ROOM]
            notes.append(f"[Line {total} is too long. Its end is missing.]")
        shown.append(text)
        size += len(text) + 1
    if goes_on_at is not None:
        notes.append(f"[The file goes on at line {goes_on_at}. It has {total} lines.]")
    return shown, notes, total


def _lines(opened: TextIO) -> Iterator[str]:
    """Return each line without its end. Of a longer one only the start is kept."""
    while piece := opened.readline(_ROOM):
        line = piece.removesuffix("\n")
        while piece and not piece.endswith("\n"):
            piece = opened.readline(_ROOM)
        yield line


def names_in(directory: Path, path: str) -> str:
    """Return the names in a folder, one in a line, and the size of each file."""
    folder = _inside(directory, path)
    if folder.is_file():
        raise FileRefusedError(f"{path} is a file. Name a folder.")
    if not folder.is_dir():
        raise FileRefusedError(f"There is no folder {path}.")
    try:
        entries = sorted(folder.iterdir(), key=lambda entry: entry.name)
        lines = [_entry(directory, entry) for entry in entries[:MAX_ENTRIES]]
    except OSError:
        raise FileRefusedError(f"{path} cannot be read.") from None
    if not lines:
        return "The folder is empty."
    if len(entries) > MAX_ENTRIES:
        lines.append(f"[{len(entries) - MAX_ENTRIES} more are not shown.]")
    return "\n".join(lines)


def _entry(directory: Path, entry: Path) -> str:
    """Name a folder, or a file with its size when that can be read."""
    if entry.is_dir():
        return f"{entry.name}/"
    try:
        # A link that leads outside says nothing about the file there.
        if not entry.resolve().is_relative_to(directory.resolve()):
            return entry.name
        return f"{entry.name} ({entry.stat().st_size} bytes)"
    except OSError:
        return entry.name


def _inside(directory: Path, path: str) -> Path:
    """Resolve a path and refuse it when it leaves the directory."""
    windows = PureWindowsPath(path)
    # A path of the other system is refused too, so the answer does not
    # depend on where the agent runs.
    if windows.drive or windows.root or PurePosixPath(path).is_absolute():
        raise FileRefusedError(
            "The path is absolute. Give a path inside the working directory."
        )
    root = directory.resolve()
    try:
        # Follows links, so a link that points outside is seen as such.
        file = (root / path).resolve()
    except (OSError, ValueError):
        raise FileRefusedError("The path is not valid.") from None
    if not file.is_relative_to(root):
        raise FileRefusedError(f"{path} is outside the working directory.")
    return file

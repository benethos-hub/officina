"""The tools that change the files of a workplace."""

from __future__ import annotations

import asyncio
from pathlib import Path

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.shared.below import open_to_read, root_of, write
from agent_xt_agents.shared.parts import TEMP, Place
from agent_xt_agents.tools.files import (
    FileRefusedError,
    directory_of,
    inside,
    refusal,
    refusal_of_any,
)
from agent_xt_agents.tools.surroundings import Context


async def write_file(
    context: Context, path: str, text: str, place: Place | None = None
) -> str:
    """Write a text file. A file that is there already is replaced as a whole.

    Folders that are missing are made.

    Args:
        path: The path of the file, relative to the working directory or to the place.
        text: The whole text of the file.
        place: The part of your workplace in which the path begins. Without it that is
            the working directory.
    """
    refuse_without_workplace(context)
    try:
        return await asyncio.to_thread(
            write_text, directory_of(context, place), path, text
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def write_in_temp(context: Context, path: str, text: str) -> str:
    """Write a text file into the part temp of the workplace, and nowhere else.

    Use it for a long result, and name the file in your answer. A file that is there
    already is replaced as a whole. Folders that are missing are made.

    Args:
        path: The path of the file, relative to the part temp.
        text: The whole text of the file.
    """
    return await write_file(context, path, text, TEMP)


async def change_file(
    context: Context, path: str, passage: str, new: str, place: Place | None = None
) -> str:
    """Replace one passage of a text file with another text.

    The passage has to stand in the file exactly once. Give it as it stands there,
    without the numbers of the lines. When it stands there more than once, give
    more of the text around it.

    Args:
        path: The path of the file, relative to the working directory or to the place.
        passage: The text to replace.
        new: The text that takes its place. An empty one removes the passage.
        place: The part of your workplace in which the path begins. Without it that is
            the working directory.
    """
    refuse_without_workplace(context)
    try:
        return await asyncio.to_thread(
            change_text, directory_of(context, place), path, passage, new
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


def refuse_without_workplace(context: Context) -> None:
    # The directory is then the working state of a person.
    if not context.deps.may_change:
        raise ToolFailed("You have no workplace, so you can change nothing.")


def write_text(directory: Path, path: str, text: str) -> str:
    """Write a file below a directory and say what was done."""
    known = _write(directory, path, text)
    return f"{path} was {'replaced' if known else 'made'}."


def change_text(directory: Path, path: str, passage: str, new: str) -> str:
    """Replace the one place where a passage stands and say so."""
    if not passage:
        raise FileRefusedError("The passage is empty.")
    try:
        # Every end of a line stays as it is.
        text = content_of(directory, path).decode()
    except UnicodeDecodeError:
        raise FileRefusedError(f"{path} is no text file.") from None
    if "\r\n" in text:
        # The tool that reads a file does not show this end of a line.
        passage, new = _with_crlf(passage), _with_crlf(new)
    # Places that overlap count too.
    first = text.find(passage)
    if first < 0:
        raise FileRefusedError(f"The passage does not stand in {path}.")
    if text.find(passage, first + 1) >= 0:
        raise FileRefusedError(
            f"The passage stands in {path} more than once. Give more of the text"
            " around it."
        )
    _write(directory, path, text[:first] + new + text[first + len(passage) :])
    return f"{path} was changed."


def _with_crlf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def content_of(directory: Path, path: str, most: int = -1) -> bytes:
    """Return the bytes of a file that an agent may change, at most so many."""
    file = _file_to_change(directory, path)
    try:
        with open_to_read(root_of(directory), file) as opened:
            return opened.read(most)
    except OSError as error:
        raise refusal(error, path) from None


def put(directory: Path, path: str, content: bytes) -> bool:
    """Write a file below a directory and say whether it was there."""
    file = _file_to_change(directory, path)
    try:
        return write(root_of(directory), file, content)
    except OSError as error:
        raise refusal_of_any(error, path, "written") from None


def _file_to_change(directory: Path, path: str) -> Path:
    """Resolve a path and refuse it when nothing may be written there."""
    if not directory.is_dir():
        raise FileRefusedError("Your workplace is closed.")
    file = inside(directory, path)
    # Git runs what some files there name.
    for part in file.relative_to(root_of(directory)).parts:
        # Windows takes some other spellings for the same name.
        if part.split(":")[0].rstrip(". ").casefold() == ".git":
            raise FileRefusedError("The folder .git belongs to Git. Leave it alone.")
    return file


def _write(directory: Path, path: str, text: str) -> bool:
    try:
        data = text.encode()
    except UnicodeEncodeError:
        raise FileRefusedError("The text holds a character that is not valid.") from (
            None
        )
    return put(directory, path, data)

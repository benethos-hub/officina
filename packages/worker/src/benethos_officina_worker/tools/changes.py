"""The tools that change the files of a workplace."""

from __future__ import annotations

import asyncio
from pathlib import Path

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.files import MAX_FILE
from benethos_officina_worker.shared.below import open_to_read, root_of, write
from benethos_officina_worker.shared.parts import (
    TEMP,
    PartGoneError,
    Place,
    is_of_git,
)
from benethos_officina_worker.tools.files import (
    FileRefusedError,
    directory_of,
    inside,
    refusal,
    refusal_of_any,
)
from benethos_officina_worker.tools.passages import replace_passage
from benethos_officina_worker.tools.surroundings import Context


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
            write_text, directory_of(context, place, path), path, text
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def write_in_temp(context: Context, path: str, text: str) -> str:
    """Write a text file into the part temp of the workplace, and nowhere else.

    Use it for work in between, such as a script that you run once, and for a long
    result. Name the file of a result in your answer as this tool names it. A file that
    is there already is replaced as a whole. Folders that are missing are made.

    Args:
        path: The path of the file, relative to the part temp or to your folder in it.
        text: The whole text of the file.
    """
    own = context.deps.temp_folder
    if own is None:
        return await write_file(context, path, text, TEMP)
    refuse_without_workplace(context)
    # An agent can give a path as an answer named it.
    path = path.removeprefix(f"../{TEMP}/").removeprefix(f"{own}/")
    try:
        said = await asyncio.to_thread(write_text, temp_to_write(context), path, text)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return f"../{TEMP}/{own}/{said}"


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
            change_text, directory_of(context, place, path), path, passage, new
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


def temp_to_write(context: Context) -> Path:
    """Return where a tool writes work in between, or raise ``FileRefusedError``."""
    try:
        return context.deps.temp_to_write()
    except PartGoneError as error:
        raise FileRefusedError(str(error)) from None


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
    content = content_of(directory, path, MAX_FILE + 1)
    # The worker holds the whole file, and no limit of a container guards it.
    if len(content) > MAX_FILE:
        raise FileRefusedError(
            f"{path} has more than {MAX_FILE // 1_000_000} megabytes. Change it with"
            " a command."
        )
    text = replace_passage(content, path, passage, new)
    _write(directory, path, text)
    return f"{path} was changed."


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
    if is_of_git(file.relative_to(root_of(directory))):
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

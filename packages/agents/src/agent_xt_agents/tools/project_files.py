"""The tools for the files of a project."""

from __future__ import annotations

import asyncio
from io import StringIO
from pathlib import Path
from typing import Final

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.shared.parts import TEMP, WORKING_COPY, Place
from agent_xt_agents.tools.changes import file_to_change, refuse_without_workplace
from agent_xt_agents.tools.files import FileRefusedError, directory_of, numbered_text
from agent_xt_agents.tools.surroundings import Context, FileInList, ProjectFiles
from agent_xt_agents.tools.texts import refuse_unfit
from agent_xt_common.messaging.files import MAX_FILE, kind_of
from agent_xt_common.texts import MAX_FILE_NAME, MAX_TEXT, is_file_name

# The room for the names in one answer. The rest is for the note at its end.
_ROOM: Final = MAX_TEXT - 200
_NO_FILES: Final = (
    "This worker does not reach the files of the project. Go on without them and say so"
    " in your answer."
)


async def list_project_files(context: Context) -> str:
    """List the files of the project: what its agents and its people saved.

    They are not the files of the repository. Of each file you see the newest version
    with its size, its kind and who saved it.
    """
    found, left_out = await _files_of(context).newest()
    if not found:
        return "The project has no files."
    lines: list[str] = []
    room = _ROOM
    for file in found:
        line = _line(file)
        room -= len(line) + 1
        if room < 0:
            break
        lines.append(line)
    if more := len(found) - len(lines) + left_out:
        lines.append(f"[{more} more are not shown.]")
    return "\n".join(lines)


async def read_project_file(
    context: Context,
    name: str,
    first_line: int = 1,
    most_lines: int | None = None,
    version: int | None = None,
) -> str:
    """Read a text file of the project, whole or in parts.

    Each line begins with its number and a tab. One answer holds a limited number
    of characters. When the file goes on, the end of the answer says at which line.

    Args:
        name: The name of the file, as the list of the files shows it.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
        version: The version to read. Without it that is the newest.
    """
    _refuse_version(version)
    file = await _files_of(context).read(name, version)
    try:
        text = file.content.decode()
    except UnicodeDecodeError:
        return (
            f"{name} is no text file. Its kind is {kind_of(name)} and it has"
            f" {len(file.content)} bytes. An agent with a workplace can fetch it and"
            " work on it with a command."
        )
    lines = (line.removesuffix("\n") for line in StringIO(text, newline=None))
    try:
        return await asyncio.to_thread(
            numbered_text, lines, name, first_line, most_lines
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def save_text(context: Context, name: str, text: str) -> str:
    """Save a text as a file of the project. It lasts after your run.

    A file that is there already gets a new version. The earlier ones stay.

    Args:
        name: One word with an ending, such as parking-fees.md. The ending says what
            the file is.
        text: The whole text of the file.
    """
    _refuse_name(name)
    refuse_unfit("text", text, MAX_FILE)
    try:
        content = text.encode()
    except UnicodeEncodeError:
        raise ToolFailed("The text holds a character that is not valid.") from None
    return await _save(context, name, content)


async def save_result(
    context: Context, path: str, name: str | None = None, place: Place | None = None
) -> str:
    """Save a file of your workplace as a file of the project. It lasts after your run.

    A file that is there already gets a new version. The earlier ones stay.

    Args:
        path: The path of the file, relative to the working directory or to the place.
        name: The name in the project: one word with an ending, such as fees.xlsx.
            Without it the file keeps its own name.
        place: The part of your workplace in which the path begins. Without it that is
            the working directory.
    """
    refuse_without_workplace(context)
    name = name or Path(path).name
    _refuse_name(name)
    try:
        directory = directory_of(context, place)
        content = await asyncio.to_thread(_content_of, directory, path)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return await _save(context, name, content)


async def fetch_project_file(
    context: Context, name: str, version: int | None = None
) -> str:
    """Copy a file of the project into the part temp of your workplace.

    A command can work with it there. A file of that name in the part is replaced.

    Args:
        name: The name of the file, as the list of the files shows it.
        version: The version to fetch. Without it that is the newest.
    """
    refuse_without_workplace(context)
    _refuse_version(version)
    file = await _files_of(context).read(name, version)
    try:
        directory = directory_of(context, TEMP)
        await asyncio.to_thread(_put, directory, name, file.content)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return (
        f"{name}, version {file.version}, lies in the part {TEMP} now. It has"
        f" {len(file.content)} bytes."
    )


def _files_of(context: Context) -> ProjectFiles:
    if context.deps.files is None:
        raise ToolFailed(_NO_FILES)
    return context.deps.files


async def _save(context: Context, name: str, content: bytes) -> str:
    strike = context.deps.strike
    # One character for each byte, so that a file of any kind can be looked at.
    if strike is not None and strike(seen := content.decode("latin-1")) != seen:
        raise ToolFailed(
            "The file holds the credential for the remote. It is not saved."
        )
    version = await _files_of(context).save(name, content)
    return f"{name} was saved to the files of the project as version {version}."


def _line(file: FileInList) -> str:
    origin = "a person" if file.thread is None else f"the thread {file.thread}"
    return (
        f"{file.name} (version {file.version}, {file.size} bytes, {kind_of(file.name)},"
        f" saved {file.saved_at:%Y-%m-%d} by {origin})"
    )


def _refuse_name(name: str) -> None:
    if not is_file_name(name):
        raise ToolFailed(
            f"{name!r} cannot be the name of a file. Take one word with an ending and"
            f" at most {MAX_FILE_NAME} characters, such as parking-fees.md. Letters,"
            " digits, hyphens and underscores are possible."
        )


def _refuse_version(version: int | None) -> None:
    if version is not None and version < 1:
        raise ToolFailed("Versions are counted from 1.")


def _content_of(directory: Path, path: str) -> bytes:
    file = file_to_change(directory, path)
    if not file.exists():
        begins = Path(path).parts[0]
        hint = " Name the part with place and give the path in it."
        of_part = begins in (WORKING_COPY, TEMP)
        raise FileRefusedError(f"There is no file {path}.{hint if of_part else ''}")
    try:
        with file.open("rb") as opened:
            # It can grow after its size was asked for.
            content = opened.read(MAX_FILE + 1)
    except OSError:
        raise FileRefusedError(f"{path} cannot be read.") from None
    if len(content) > MAX_FILE:
        raise FileRefusedError(
            f"{path} has more than {MAX_FILE // 1_000_000} megabytes. A file of the"
            " project cannot be larger."
        )
    return content


def _put(directory: Path, name: str, content: bytes) -> None:
    file = file_to_change(directory, name)
    try:
        file.write_bytes(content)
    except OSError:
        raise FileRefusedError(f"{name} cannot be written.") from None

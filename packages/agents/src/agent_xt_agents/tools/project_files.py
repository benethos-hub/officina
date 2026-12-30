"""The tools for the files of a project."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Final

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.reading.program.answers import Document, Refused
from agent_xt_agents.reading.reader import BY_COMMAND, SENTENCES
from agent_xt_agents.shared.containers import ContainerError
from agent_xt_agents.shared.parts import TEMP, WORKING_COPY, Place
from agent_xt_agents.tools.changes import content_of, put, refuse_without_workplace
from agent_xt_agents.tools.encodings import UTF_8, decoded
from agent_xt_agents.tools.files import (
    FileMissingError,
    FileRefusedError,
    directory_of,
    piece_of_text,
)
from agent_xt_agents.tools.passages import encoded, replace_passage
from agent_xt_agents.tools.surroundings import (
    Context,
    FileInList,
    OutdatedError,
    ProjectFiles,
)
from agent_xt_agents.tools.texts import refuse_unfit
from agent_xt_common.messaging.files import MAX_FILE, can_be_text, kind_of
from agent_xt_common.texts import MAX_FILE_NAME, MAX_TEXT, is_file_name

# The room for the names in one answer. The rest is for the note at its end.
_ROOM: Final = MAX_TEXT - 200
_MOST: Final = f"{MAX_FILE // 1_000_000} megabytes"
# How often a change is made anew when somebody saved the file meanwhile.
_TRIES: Final = 3
_WHAT_IT_IS: Final = {"pdf": "PDF", "word": "Word document", "excel": "Excel table"}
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
    """Read a file of the project, whole or in parts.

    Of a PDF, a Word document and an Excel table you get the text. Each line begins with
    its number and a tab. One answer holds a limited number of characters. When the file
    goes on, the end of the answer says at which line.

    Args:
        name: The name of the file, as the list of the files shows it.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
        version: The version to read. Without it that is the newest.
    """
    _refuse_version(version)
    content = (await _files_of(context).read(name, version)).content
    about, text = await _text_of(context, name, content)
    piece = await asyncio.to_thread(piece_of_text, text, name, first_line, most_lines)
    return f"[{about}]\n{piece}" if about else piece


async def save_text(context: Context, name: str, text: str) -> str:
    """Save a text as a file of the project. It lasts after your run.

    A file that is there already gets a new version. The earlier ones stay.

    Args:
        name: One word with an ending, such as parking-fees.md. The ending says what
            the file is.
        text: The whole text of the file.
    """
    _refuse_name(name)
    _refuse_no_text(name)
    refuse_unfit("text", text, MAX_FILE)
    try:
        content = encoded(text)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return await _save(context, name, content)


async def change_project_file(
    context: Context, name: str, passage: str, new: str
) -> str:
    """Replace one passage in the newest version of a text file of the project.

    The result is saved as a new version, and the earlier ones stay. The passage has to
    stand in the file exactly once. Give it as it stands there, without the numbers of
    the lines. When it stands there more than once, give more of the text around it.

    Args:
        name: The name of the file, as the list of the files shows it.
        passage: The text to replace.
        new: The text that takes its place. An empty one removes the passage.
    """
    _refuse_no_text(name)
    for _ in range(_TRIES):
        file = await _files_of(context).read(name, None)
        try:
            text = replace_passage(file.content, name, passage, new)
            content = encoded(text)
        except FileRefusedError as error:
            raise ToolFailed(str(error)) from None
        if len(content) > MAX_FILE:
            raise ToolFailed(f"{name} would be larger than {_MOST}. It is not changed.")
        try:
            return await _save(context, name, content, made_from=file.version)
        except OutdatedError:
            # Somebody saved the file meanwhile. That change must not get lost.
            continue
    raise ToolFailed(f"Others change {name} at this moment. Read it and try it again.")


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
        directory = directory_of(context, place, path)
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
        await asyncio.to_thread(put, directory, name, file.content)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return (
        f"{name}, version {file.version}, lies in the part {TEMP} now. It has"
        f" {len(file.content)} bytes."
    )


async def _text_of(context: Context, name: str, content: bytes) -> tuple[str, str]:
    """Return what an agent is told about a file, if anything, and its text."""
    # A PDF can consist of plain characters alone.
    if not content.startswith(b"%PDF-"):
        found = await asyncio.to_thread(decoded, content, name)
        if found is not None:
            text, encoding = found
            if encoding == UTF_8:
                return "", text
            return f"This file is not in UTF-8. It was read as {encoding}.", text
    return await _document(context, name, content)


async def _document(context: Context, name: str, content: bytes) -> tuple[str, str]:
    if context.deps.reader is None:
        raise ToolFailed(
            f"{name} is no text in UTF-8, and this worker cannot open other files."
        )
    try:
        answer, text = await context.deps.reader.prepared(content)
    except ContainerError as error:
        raise ToolFailed(f"{name} could not be opened. {error}") from None
    if isinstance(answer, Refused):
        raise ToolFailed(f"{name} {SENTENCES[answer.reason]}")
    if not isinstance(answer, Document):
        raise ToolFailed(f"{name} is a picture. {BY_COMMAND}")
    about = f"This is the text of a {_WHAT_IT_IS[answer.kind]}, without its layout."
    if answer.cut:
        about += f" The document is longer than this text. {BY_COMMAND}"
    return about, text.decode()


def _files_of(context: Context) -> ProjectFiles:
    if context.deps.files is None:
        raise ToolFailed(_NO_FILES)
    return context.deps.files


async def _save(
    context: Context, name: str, content: bytes, made_from: int | None = None
) -> str:
    strike = context.deps.strike
    # One character for each byte, so that a file of any kind can be looked at.
    if strike is not None and strike(seen := content.decode("latin-1")) != seen:
        raise ToolFailed(
            "The file holds the credential for the remote. It is not saved."
        )
    version = await _files_of(context).save(name, content, made_from)
    return f"{name} was saved to the files of the project as version {version}."


def _line(file: FileInList) -> str:
    origin = "a person" if file.thread is None else f"the thread {file.thread}"
    if file.by_coordinator:
        origin = "the coordinator"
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


def _refuse_no_text(name: str) -> None:
    if not can_be_text(name):
        raise ToolFailed(
            "A text cannot become a file of this kind. Take an ending such as .md or"
            " .csv, or leave it to an agent with a workplace."
        )


def _refuse_version(version: int | None) -> None:
    if version is not None and version < 1:
        raise ToolFailed("Versions are counted from 1.")


def _content_of(directory: Path, path: str) -> bytes:
    try:
        content = content_of(directory, path, MAX_FILE + 1)
    except FileMissingError as error:
        if Path(path).parts[0] not in (WORKING_COPY, TEMP):
            raise
        raise FileRefusedError(
            f"{error} Name the part with place and give the path in it."
        ) from None
    if len(content) > MAX_FILE:
        raise FileRefusedError(
            f"{path} has more than {_MOST}. A file of the project cannot be larger."
        )
    return content

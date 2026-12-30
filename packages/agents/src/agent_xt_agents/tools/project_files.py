"""The tools for the files of a project."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Final

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage

from agent_xt_agents.reading.program.answers import Document, Picture, Refused
from agent_xt_agents.reading.reader import BY_COMMAND, SENTENCES
from agent_xt_agents.shared.below import root_of
from agent_xt_agents.shared.containers import ContainerError
from agent_xt_agents.shared.parts import TEMP, WORKING_COPY, Place
from agent_xt_agents.tools.changes import content_of, put, refuse_without_workplace
from agent_xt_agents.tools.encodings import UTF_8, decoded
from agent_xt_agents.tools.files import (
    FileMissingError,
    FileRefusedError,
    directory_of,
    inside,
    piece_of_text,
)
from agent_xt_agents.tools.passages import encoded, replace_passage
from agent_xt_agents.tools.pictures import picture_of
from agent_xt_agents.tools.surroundings import (
    Context,
    FileContent,
    FileInList,
    Listed,
    NewVersion,
    OutdatedError,
    ProjectFiles,
    Surroundings,
)
from agent_xt_agents.tools.texts import refuse_unfit
from agent_xt_common.messaging.files import MAX_FILE, FileSide, can_be_text, kind_of
from agent_xt_common.texts import MAX_FILE_NAME, MAX_TEXT, cut_name, is_file_name

# The room for the names in one answer. The rest is for the note at its end.
_ROOM: Final = MAX_TEXT - 300
_MOST: Final = f"{MAX_FILE // 1_000_000} megabytes"
# How often a change is made anew when somebody saved the file meanwhile.
_TRIES: Final = 3
_WHAT_IT_IS: Final = {"pdf": "PDF", "word": "Word document", "excel": "Excel table"}
_NO_FILES: Final = (
    "This worker does not reach the files of the project. Go on without them and say so"
    " in your answer."
)


async def list_project_files(context: Context) -> str:
    """List the attachments and the results of the project.

    Persons gave the attachments: files, links and folders. Agents saved the results.
    They are not the files of the repository. Of each file you see the newest version
    with its size, its kind and who saved it.
    """
    listed = await files_of(context.deps).listed()
    given = [_line(one) for one in _by_name(listed, FileSide.ATTACHMENTS)]
    saved = [_line(one) for one in _by_name(listed, FileSide.RESULTS)]
    # The names of the links and folders are short, and there are few.
    names = [
        f"{what}: {', '.join(those)}"
        for what, those in (("Links", listed.links), ("Folders", listed.folders))
        if those
    ]
    room = _ROOM - sum(len(one) + 1 for one in names)
    # Many files of one side do not push out those of the other.
    for_saved = min(room // 2, sum(len(one) + 1 for one in saved))
    parts = []
    if given or names:
        lines = _fitting(given, room - for_saved, listed.attachments_left_out)
        head = "Attachments, which persons gave the project:"
        parts.append("\n".join([head, *lines, *names]))
        room -= sum(len(one) + 1 for one in lines)
    if saved:
        lines = _fitting(saved, room, listed.results_left_out)
        parts.append("\n".join(["Results, which agents saved:", *lines]))
    return "\n\n".join(parts) or "The project has no attachments and no results."


def _by_name(listed: Listed, side: FileSide) -> list[FileInList]:
    return sorted(listed.of(side), key=lambda one: one.name)


def _fitting(lines: list[str], room: int, left_out: int) -> list[str]:
    """Return the first lines that fit, and how many more there are."""
    fitting = []
    for line in lines:
        room -= len(line) + 1
        if room < 0:
            break
        fitting.append(line)
    if more := len(lines) - len(fitting) + left_out:
        fitting.append(f"[{more} more are not shown.]")
    return fitting


async def read_project_file(
    context: Context,
    name: str,
    first_line: int = 1,
    most_lines: int | None = None,
    version: int | None = None,
) -> str | list[str | BinaryImage]:
    """Read a file of the project, whole or in parts.

    Of a PDF, a Word document and an Excel table you get the text. A picture is shown to
    you. Each line of a text begins with its number and a tab. One answer holds a
    limited number of characters. When the file goes on, the end of the answer says at
    which line.

    Args:
        name: The name of the file, as the list of the files shows it.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
        version: The version to read. Without it that is the newest.
    """
    _refuse_version(version)
    file = await files_of(context.deps).read(name, version)
    shown = await _shown(context.deps, file, first_line, most_lines)
    await _note(context.deps, file, version)
    return shown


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
    return await _save_whole(context, NewVersion(name, content))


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
        file = await files_of(context.deps).read(name, None)
        try:
            text = replace_passage(file.content, name, passage, new)
            content = encoded(text)
        except FileRefusedError as error:
            raise ToolFailed(str(error)) from None
        if len(content) > MAX_FILE:
            raise ToolFailed(f"{name} would be larger than {_MOST}. It is not changed.")
        try:
            return await _save(context, NewVersion(name, content, file.version))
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
        copy_of = await _in_repository(context, directory, path, len(content))
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    new = NewVersion(name, content, from_workplace=True, copy_of=copy_of)
    return await _save_whole(context, new)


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
    file = await files_of(context.deps).read(name, version)
    try:
        directory = directory_of(context, TEMP)
        await asyncio.to_thread(put, directory, name, file.content)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    await _note(context.deps, file, version)
    return (
        f"{name}, version {file.version}, lies in the part {TEMP} now. It has"
        f" {len(file.content)} bytes."
    )


async def _shown(
    around: Surroundings, file: FileContent, first_line: int, most_lines: int | None
) -> str | list[str | BinaryImage]:
    """Return a file as the agent gets it, or raise ``ToolFailed``."""
    found = await _plain_text(file)
    if found is None:
        answer, data = await opened(around, file)
        if isinstance(answer, Picture):
            around.pictures.take(file.name)
            picture = picture_of(
                file.name, file.version, file.content, answer.kind, data
            )
            return [_about_picture(file, answer), picture]
        found = _about_document(answer), data.decode()
    about, text = found
    piece = await asyncio.to_thread(
        piece_of_text, text, file.name, first_line, most_lines
    )
    return f"[{about}]\n{piece}" if about else piece


async def _plain_text(file: FileContent) -> tuple[str, str] | None:
    """Return what an agent is told about a text, if anything, and the text.

    Return ``None`` for a file that is no text.
    """
    # A PDF can consist of plain characters alone.
    if file.content.startswith(b"%PDF-"):
        return None
    found = await asyncio.to_thread(decoded, file.content, file.name)
    if found is None:
        return None
    text, encoding = found
    if encoding == UTF_8:
        return "", text
    return f"This file is not in UTF-8. It was read as {encoding}.", text


async def opened(
    around: Surroundings, file: FileContent
) -> tuple[Picture | Document, bytes]:
    """Have a file opened that is no text, or raise ``ToolFailed`` with the reason."""
    if around.reader is None:
        raise ToolFailed(
            f"{file.name} is no text in UTF-8, and this worker cannot open other files."
        )
    try:
        answer, data = await around.reader.prepared(file.content)
    except ContainerError as error:
        raise ToolFailed(f"{file.name} could not be opened. {error}") from None
    if isinstance(answer, Refused):
        raise ToolFailed(f"{file.name} {SENTENCES[answer.reason]}")
    return answer, data


def _about_document(document: Document) -> str:
    about = f"This is the text of a {_WHAT_IT_IS[document.kind]}, without its layout."
    if document.cut:
        about += f" The document is longer than this text. {BY_COMMAND}"
    return about


def _about_picture(file: FileContent, picture: Picture) -> str:
    """Say how large a picture is, and with what size a model gets it."""
    width, height = picture.original
    about = f"{file.name}, version {file.version}, is a picture of {width} x {height}"
    about += " pixels."
    if picture.turned:
        about += " It was turned upright, as the camera had noted."
    if picture.shown != picture.original:
        width, height = picture.shown
        about += (
            f" You get it with {width} x {height} pixels. When small print matters, an"
            " agent with a workplace can cut out a part and save it as a file of the"
            " project."
        )
    return f"[{about}]"


def files_of(around: Surroundings) -> ProjectFiles:
    """Return the files of the project, or raise ``ToolFailed`` without them."""
    if around.files is None:
        raise ToolFailed(_NO_FILES)
    return around.files


async def _newest(around: Surroundings, name: str) -> FileInList | None:
    """Return what the list says of a file, if the project has it."""
    listed = await files_of(around).listed()
    return next((one for one in listed.files if one.name == name), None)


async def _note(around: Surroundings, file: FileContent, asked_for: int | None) -> None:
    """Note that the agent knows a version of a file, unless there is a newer one."""
    if asked_for is not None:
        newest = await _newest(around, file.name)
        if newest is None or newest.version != file.version:
            return
    around.versions[file.name] = file.version


async def _save_whole(context: Context, new: NewVersion) -> str:
    """Save a file, unless others saved a newer version than the agent knows.

    What it saves holds nothing of that version. One that the agent does not know at all
    is saved as the next one, and so is a copy. The repository decides on a copy.
    """
    known = None if new.copy_of else context.deps.versions.get(new.name)
    try:
        return await _save(context, replace(new, made_from=known))
    except OutdatedError:
        newest = await _newest(context.deps, new.name)
    if newest is None:
        # Somebody removed the file meanwhile. So there is nothing to take out.
        return await _save(context, new)
    file = await files_of(context.deps).read(new.name, newest.version)
    if file.content == new.content:
        # The worker was lost right after it saved this, and the call is made again.
        context.deps.versions[new.name] = newest.version
        return _saved(new.name, newest.version)
    raise ToolFailed(
        f"{new.name} is not saved, so that nothing gets lost. You know version {known}"
        f" of it. Meanwhile version {newest.version} came from {_origin(newest)}. Read"
        " or fetch that one, make your changes in it and save it. If you cannot, save"
        " yours under another name and say so in your answer."
    )


async def _save(context: Context, new: NewVersion) -> str:
    strike = context.deps.strike
    # One character for each byte, so that a file of any kind can be looked at.
    if strike is not None and strike(seen := new.content.decode("latin-1")) != seen:
        raise ToolFailed(
            "The file holds the credential for the remote. It is not saved."
        )
    version = await files_of(context.deps).save(new)
    # An agent can change a passage of a version that it does not know as a whole.
    if new.made_from in (None, context.deps.versions.get(new.name)):
        context.deps.versions[new.name] = version
    return _saved(new.name, version)


def _saved(name: str, version: int) -> str:
    return f"{name} was saved to the files of the project as version {version}."


async def _in_repository(
    context: Context, directory: Path, path: str, size: int
) -> str | None:
    """Return where a file of the workplace lies in the repository.

    Return ``None`` when it does not get there, as all that lies in the part temp.
    """
    in_repository = context.deps.in_repository
    if in_repository is None or directory.name != WORKING_COPY:
        return None
    place = inside(directory, path).relative_to(root_of(directory)).as_posix()
    gets_there = await asyncio.to_thread(in_repository, place, size)
    return cut_name(place) if gets_there else None


def _origin(file: FileInList) -> str:
    if file.by_coordinator:
        return "the coordinator"
    return "a person" if file.thread is None else f"the thread {file.thread}"


def _line(file: FileInList) -> str:
    origin = _origin(file)
    if file.copy_of is not None:
        origin += f", a copy of {file.copy_of} in the repository"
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

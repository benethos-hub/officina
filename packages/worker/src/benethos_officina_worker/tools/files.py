"""The tools for the files and folders of the working directory."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from io import StringIO, TextIOWrapper
from pathlib import Path, PurePosixPath, PureWindowsPath
from stat import S_ISDIR, S_ISREG
from typing import BinaryIO, Final, TextIO

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage

from benethos_officina_common.messaging.console import Papers
from benethos_officina_common.messaging.files import MAX_FILE
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_worker.reading.program.answers import Picture
from benethos_officina_worker.reading.program.kinds import (
    can_be_document,
    is_pdf,
    is_picture,
)
from benethos_officina_worker.reading.reader import BY_COMMAND_THERE
from benethos_officina_worker.shared.below import (
    Entry,
    NotPlainError,
    PathChangedError,
    entries_of,
    open_to_read,
    root_of,
    state_of,
)
from benethos_officina_worker.shared.folders import Folder, FolderError
from benethos_officina_worker.shared.parts import PartGoneError, Place
from benethos_officina_worker.tools.opening import (
    about_document,
    opened,
    opened_picture,
    shown,
)
from benethos_officina_worker.tools.outside import behind_link, from_outside
from benethos_officina_worker.tools.parts import numbered_part
from benethos_officina_worker.tools.pictures import Origin, checksum_of
from benethos_officina_worker.tools.surroundings import Context, Surroundings
from benethos_officina_worker.tools.texts import sendable

# The most names in the list of one folder.
MAX_ENTRIES = 500
# A PDF begins with this many bytes that say what it is.
_LENGTH_OF_PDF_MARK = 5
# The lines of a text are counted to its end. A larger file would hold the turn for
# hours.
MOST_READ = 200_000_000
# The room for the lines in one answer. The rest is for the notes at its end and for
# the words in front of a source from outside.
_ROOM = MAX_TEXT - 500
# What a source from outside gives an agent, in the words of the mark.
_LINES: Final = "The numbered lines"
_NAMES: Final = "The names"
_PICTURE: Final = "The contents of the picture"


_NO_PAPER = (
    "{path} is none of the papers that you may read. List the working directory to see"
    " them."
)


class FileRefusedError(Exception):
    """A file is not read. The text says why, in words for the model."""


class FileMissingError(FileRefusedError):
    """There is no such file."""


class NoTextError(FileRefusedError):
    """A file is no text in UTF-8."""

    def __init__(self, path: str) -> None:
        super().__init__(f"{path} is no text in UTF-8.")


async def read_file(
    context: Context,
    path: str,
    first_line: int = 1,
    most_lines: int | None = None,
    place: str | None = None,
    page: int | None = None,
) -> str | list[str | BinaryImage]:
    """Read a file, whole or in parts, or look at a picture.

    Of a PDF, a Word document and an Excel table you get the text. Each line of a text
    begins with its number and a tab. One answer holds a limited number of characters.
    When the file goes on, the end of the answer says at which line.

    Args:
        path: The path of the file, relative to the working directory or to the place.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
        place: The part of your workplace or the link to source code in which the
            path begins. Without it that is the working directory.
        page: The page of a PDF to look at as a picture. The first one is page 1.
            Without it you get the text of the PDF.
    """
    around = context.deps
    if page is not None:
        return await _page(around, path, place, page)
    try:
        folder = await _folder_to_read(around, place, path)
        # A large file takes a while. The worker does other things meanwhile.
        text = await asyncio.to_thread(
            read_text, folder.path, path, first_line, most_lines, papers=around.papers
        )
    except NoTextError:
        return await _no_text(around, path, place, first_line, most_lines)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return _marked(folder, _LINES, text)


def _marked(folder: Folder, what: str, text: str) -> str:
    """Say in front of a text that it comes from outside, when a link leads to it."""
    if folder.link is None:
        return text
    source = behind_link(folder.link, folder.commit)
    return f"{from_outside(what, source)}\n{text}"


async def _page(
    around: Surroundings, path: str, place: str | None, page: int
) -> list[str | BinaryImage]:
    """Show a page of a PDF, or raise ``ToolFailed``."""
    content, folder = await _content_in(around, path, place)
    _refuse_size(content, path)
    picture, data = await opened_picture(around, path, content, page)
    made_from, made = checksum_of(content), checksum_of(data)
    origin = Origin(path, None, made_from, made, place, page)
    return _shown(around, folder, picture, data, origin)


def _shown(
    around: Surroundings, folder: Folder, picture: Picture, data: bytes, origin: Origin
) -> list[str | BinaryImage]:
    # One text stands in front of a picture. The pages show two of them as a list.
    return [
        _marked(folder, _PICTURE, one) if isinstance(one, str) else one
        for one in shown(around, picture, data, origin)
    ]


def _refuse_size(content: bytes, path: str) -> None:
    if len(content) > MAX_FILE:
        most = MAX_FILE // 1_000_000
        raise ToolFailed(
            f"{path} has more than {most} megabytes. No larger picture or document is"
            " opened."
        )


async def _no_text(
    around: Surroundings,
    path: str,
    place: str | None,
    first_line: int,
    most_lines: int | None,
) -> str | list[str | BinaryImage]:
    """Show a picture or return the text of a document, or raise ``ToolFailed``."""
    content, folder = await _content_in(around, path, place)
    if not is_picture(content) and not can_be_document(content):
        raise ToolFailed(str(NoTextError(path)))
    _refuse_size(content, path)
    answer, data = await opened(around, path, content, BY_COMMAND_THERE)
    if isinstance(answer, Picture):
        origin = Origin(path, None, checksum_of(content), checksum_of(data), place)
        return _shown(around, folder, answer, data, origin)
    piece = await asyncio.to_thread(
        piece_of_text, data.decode(), path, first_line, most_lines
    )
    about = about_document(answer, BY_COMMAND_THERE)
    return _marked(folder, _LINES, f"[{about}]\n{piece}")


async def content_at(around: Surroundings, path: str, place: str | None) -> bytes:
    """Return what a file holds that an agent may read, or raise ``ToolFailed``.

    Of a larger file it is one byte more than ``MAX_FILE``.
    """
    content, _ = await _content_in(around, path, place)
    return content


async def _content_in(
    around: Surroundings, path: str, place: str | None
) -> tuple[bytes, Folder]:
    """Return the same with the folder in which the file lies."""
    try:
        folder = await _folder_to_read(around, place, path)
        content = await asyncio.to_thread(_content_of, folder.path, path, around.papers)
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return content, folder


async def list_folder(
    context: Context, path: str = ".", place: str | None = None
) -> str:
    """List the files and folders in a folder.

    The name of a folder ends with a slash. After the name of a file stands its
    size in bytes, in parentheses.

    Args:
        path: The path of the folder, relative to the working directory or to the place.
        place: The part of your workplace or the link to source code in which the
            path begins. Without it that is the working directory.
    """
    try:
        folder = await _folder_to_read(context.deps, place, path)
        # A large folder takes a while, as a large file does.
        names = await asyncio.to_thread(
            names_in, folder.path, path, context.deps.papers
        )
    except FileRefusedError as error:
        raise ToolFailed(str(error)) from None
    return _marked(folder, _NAMES, names)


def directory_of(context: Context, place: Place | None, path: str = "") -> Path:
    """Return the folder that a path may not leave, or raise ``FileRefusedError``."""
    try:
        return context.deps.directory(place, path)
    except PartGoneError as error:
        raise FileRefusedError(str(error)) from None


async def _folder_to_read(around: Surroundings, place: str | None, path: str) -> Folder:
    try:
        return await around.folder_to_read(place, path)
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

    With ``papers`` nothing else is read than these files and folders. A PDF counts as
    no text, also when it consists of plain characters alone.
    """
    try:
        with (
            _to_read(directory, path, papers) as opened,
            TextIOWrapper(opened, encoding="utf-8") as text,
        ):
            if os.fstat(opened.fileno()).st_size > MOST_READ:
                raise FileRefusedError(
                    f"{path} has more than {MOST_READ // 1_000_000} megabytes. Read a"
                    " piece of it with a command."
                )
            if is_pdf(text.buffer.read(_LENGTH_OF_PDF_MARK)):
                raise NoTextError(path)
            text.seek(0)
            return numbered_text(_lines(text), path, first_line, most_lines)
    except UnicodeDecodeError:
        raise NoTextError(path) from None


def _content_of(directory: Path, path: str, papers: Papers | None) -> bytes:
    with _to_read(directory, path, papers) as opened:
        return opened.read(MAX_FILE + 1)


@contextmanager
def _to_read(directory: Path, path: str, papers: Papers | None) -> Iterator[BinaryIO]:
    """Open a file that an agent may read, or raise ``FileRefusedError``."""
    file = inside(directory, path)
    if not _is_below(file, _roots(directory, papers)):
        raise FileRefusedError(_NO_PAPER.format(path=path))
    try:
        with open_to_read(root_of(directory), file) as opened:
            yield opened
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
    lines = [sendable(_line(entry, folder, root, roots)) for entry in entries]
    if total > MAX_ENTRIES:
        lines.append(f"[{total - MAX_ENTRIES} more are not shown.]")
    return "\n".join(lines)


def _names_of(directory: Path, papers: Papers) -> str:
    """Return the papers as they were named, one in a line."""
    lines = []
    for paper in papers:
        place = _place_of(directory, paper)
        if place is None:
            continue
        try:
            state = state_of(root_of(directory), place)
        except OSError:
            continue
        if S_ISDIR(state.st_mode) or S_ISREG(state.st_mode):
            lines.append(_named(paper, state))
    return "\n".join(lines) or "None of the papers of the project is there."


def _roots(directory: Path, papers: Papers | None) -> list[Path]:
    """Return the places below which an agent reads."""
    if papers is None:
        return [root_of(directory)]
    places = (_place_of(directory, paper) for paper in papers)
    return [place for place in places if place is not None]


def _place_of(directory: Path, paper: str) -> Path | None:
    """Return where a paper lies, or ``None`` for one with a link on its way.

    A commit can make a paper a link. It would open what the link leads to.
    """
    with suppress(FileRefusedError):
        place = inside(directory, paper)
        if place == root_of(directory) / paper:
            return place
    return None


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

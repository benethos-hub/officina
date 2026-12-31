"""Has a file opened that is no text, and shows an agent a picture."""

from __future__ import annotations

from typing import Final

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage

from benethos_officina_worker.reading.program.answers import Document, Picture, Refused
from benethos_officina_worker.reading.program.kinds import is_pdf
from benethos_officina_worker.reading.reader import BY_COMMAND, SCAN_TO_SEE, SENTENCES
from benethos_officina_worker.shared.containers import ContainerError
from benethos_officina_worker.tools.pictures import Origin, picture_of
from benethos_officina_worker.tools.surroundings import Surroundings

_WHAT_IT_IS: Final = {
    "pdf": "a PDF",
    "word": "a Word document",
    "excel": "an Excel table",
}
# How many rows of pages without a text an agent is told of.
_MOST_ROWS: Final = 20


async def opened(
    around: Surroundings,
    name: str,
    content: bytes,
    by_command: str = BY_COMMAND,
    page: int | None = None,
) -> tuple[Picture | Document, bytes]:
    """Have a file opened that is no text, or raise ``ToolFailed`` with the reason.

    With ``page`` the answer is a picture of this page of a PDF.
    ``by_command`` says what a command could do with a file that is not opened.
    """
    if page is not None and not is_pdf(content):
        raise ToolFailed(f"{name} is no PDF. Read it without page.")
    if around.reader is None:
        raise ToolFailed(
            f"{name} is no text in UTF-8, and this worker cannot open other files."
        )
    try:
        answer, data = await around.reader.prepared(content, page)
    except ContainerError as error:
        raise ToolFailed(f"{name} could not be opened. {error}") from None
    if isinstance(answer, Refused):
        raise ToolFailed(f"{name} {_why(around, answer, by_command)}")
    return answer, data


def _why(around: Surroundings, refused: Refused, by_command: str) -> str:
    """Say why a file was not opened, and what the agent can do."""
    sentence = SENTENCES[refused.reason]
    if refused.reason == "scan" and around.pictures.sees:
        sentence = SCAN_TO_SEE
    return sentence.replace("{else}", by_command).replace("{pages}", str(refused.pages))


async def opened_picture(
    around: Surroundings, name: str, content: bytes, page: int | None = None
) -> tuple[Picture, bytes]:
    """Have a picture opened, or raise ``ToolFailed`` with the reason."""
    answer, data = await opened(around, name, content, page=page)
    if not isinstance(answer, Picture):
        raise ToolFailed(f"{name} is not read as a picture now.")
    return answer, data


def shown(
    around: Surroundings, picture: Picture, data: bytes, origin: Origin
) -> list[str | BinaryImage]:
    """Return a picture for the model of an agent. A text on it stands in front.

    Raise ``ToolFailed`` when the agent does not get it.
    """
    around.pictures.take(origin.name)
    return [_about(picture, origin), picture_of(origin, picture.kind, data)]


def about_document(document: Document, by_command: str = BY_COMMAND) -> str:
    """Say what kind of document a text comes from, and whether that is all of it."""
    about = f"This is the text of {_WHAT_IT_IS[document.kind]}, without its layout."
    if document.cut:
        about += f" The document is longer than this text. {by_command}"
    if document.without_text:
        about += (
            f" No text is on these pages: {_numbers(document.without_text)}. Give page"
            " to look at one of them."
        )
    return about


def _numbers(pages: tuple[int, ...]) -> str:
    """Write numbers in rising order in a short way, such as 2, 5-9."""
    rows: list[list[int]] = []
    for page in pages:
        if rows and rows[-1][-1] == page - 1:
            rows[-1][1:] = [page]
        else:
            rows.append([page])
    more = " and more" if len(rows) > _MOST_ROWS else ""
    return ", ".join("-".join(map(str, row)) for row in rows[:_MOST_ROWS]) + more


def _about(picture: Picture, origin: Origin) -> str:
    """Say how large a picture is, and with what size a model gets it."""
    name = origin.name
    if origin.version is not None:
        name += f", version {origin.version},"
    width, height = picture.original
    if picture.pages is not None:
        about = f"{name} is drawn here with {width} x {height} pixels."
        return f"[{about} The number of pages is {picture.pages}.]"
    about = f"{name} is a picture of {width} x {height} pixels."
    if picture.turned:
        about += " It was turned upright, as the camera had noted."
    if picture.shown != picture.original:
        width, height = picture.shown
        about += (
            f" You get it with {width} x {height} pixels. When small print matters, an"
            " agent with a workplace can cut out a part and look at that."
        )
    return f"[{about}]"

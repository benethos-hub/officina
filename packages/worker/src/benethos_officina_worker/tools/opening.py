"""Has a file opened that is no text, and shows an agent a picture."""

from __future__ import annotations

from typing import Final

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage

from benethos_officina_worker.reading.program.answers import Document, Picture, Refused
from benethos_officina_worker.reading.reader import BY_COMMAND, SENTENCES
from benethos_officina_worker.shared.containers import ContainerError
from benethos_officina_worker.tools.pictures import Origin, picture_of
from benethos_officina_worker.tools.surroundings import Surroundings

_WHAT_IT_IS: Final = {
    "pdf": "a PDF",
    "word": "a Word document",
    "excel": "an Excel table",
}


async def opened(
    around: Surroundings, name: str, content: bytes, by_command: str = BY_COMMAND
) -> tuple[Picture | Document, bytes]:
    """Have a file opened that is no text, or raise ``ToolFailed`` with the reason.

    ``by_command`` says what a command could do with a file that is not opened.
    """
    if around.reader is None:
        raise ToolFailed(
            f"{name} is no text in UTF-8, and this worker cannot open other files."
        )
    try:
        answer, data = await around.reader.prepared(content)
    except ContainerError as error:
        raise ToolFailed(f"{name} could not be opened. {error}") from None
    if isinstance(answer, Refused):
        why = SENTENCES[answer.reason].replace("{else}", by_command)
        raise ToolFailed(f"{name} {why}")
    return answer, data


async def opened_picture(
    around: Surroundings, name: str, content: bytes
) -> tuple[Picture, bytes]:
    """Have a picture opened, or raise ``ToolFailed`` with the reason."""
    answer, data = await opened(around, name, content)
    if not isinstance(answer, Picture):
        raise ToolFailed(f"{name} is not read as a picture now.")
    return answer, data


def shown(
    around: Surroundings, picture: Picture, data: bytes, origin: Origin
) -> list[str | BinaryImage]:
    """Return a picture for the model of an agent. A text on it stands in front.

    Raise ``ToolFailed`` when the agent does not get it.
    """
    around.pictures.take(origin.file)
    return [_about(picture, origin), picture_of(origin, picture.kind, data)]


def about_document(document: Document, by_command: str = BY_COMMAND) -> str:
    """Say what kind of document a text comes from, and whether that is all of it."""
    about = f"This is the text of {_WHAT_IT_IS[document.kind]}, without its layout."
    if document.cut:
        about += f" The document is longer than this text. {by_command}"
    return about


def _about(picture: Picture, origin: Origin) -> str:
    """Say how large a picture is, and with what size a model gets it."""
    name = origin.file
    if origin.version is not None:
        name += f", version {origin.version},"
    width, height = picture.original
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

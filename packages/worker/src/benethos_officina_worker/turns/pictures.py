"""The pictures in the messages between an agent and its model.

A picture is too large for a stored step. The step names the file that it was made from.
A later turn has the picture made ready again.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from typing import Any

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    BinaryImage,
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ToolReturnPart,
    UserContent,
    UserPromptPart,
)

from benethos_officina_common.messaging.files import FileOfTask, is_picture
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.tools.files import content_at
from benethos_officina_worker.tools.opening import opened_picture, shown
from benethos_officina_worker.tools.pictures import Origin, checksum_of, origin_of
from benethos_officina_worker.tools.saving import files_of
from benethos_officina_worker.tools.surroundings import Surroundings

_log = logging.getLogger(__name__)

# Returns what takes the place of a picture.
Change = Callable[[BinaryImage, Origin], BinaryImage | str]


def without_pictures(message: ModelMessage) -> ModelMessage:
    """Return a message as a step stores it. Its pictures are empty and named."""
    return _changed(message, lambda picture, _: replace(picture, data=b""))


async def with_those_given(
    text: str, briefing: Briefing, around: Surroundings
) -> str | list[UserContent]:
    """Return what an agent begins with, and behind it the pictures of its task.

    An agent whose type reads no file of the project gets the names alone. Where a
    picture cannot be shown, a sentence says why.
    """
    if "read_project_file" not in briefing.type.tools:
        return text
    shown_too: list[UserContent] = []
    for one in briefing.files:
        if is_picture(one.name):
            shown_too += await _shown(one, around)
    return [text, *shown_too] if shown_too else text


async def _shown(file: FileOfTask, around: Surroundings) -> Sequence[UserContent]:
    try:
        content = (await files_of(around).read(file.name, file.version)).content
        made, data = await opened_picture(around, file.name, content)
        made_from = checksum_of(content), checksum_of(data)
        origin = Origin(file.name, file.version, *made_from)
        return shown(around, made, data, origin)
    except ToolFailed as error:
        return [f"[{error.message}]"]


async def with_pictures(
    messages: list[ModelMessage], around: Surroundings
) -> list[ModelMessage]:
    """Return stored messages as the model got them, and count their pictures.

    Where a picture cannot be had again, a sentence says why.
    """
    again: dict[Origin, BinaryImage | str] = {}
    for picture, origin in _pictures_in(messages):
        if origin not in again:
            again[origin] = await _again(picture, origin, around)
    filled = [_changed(one, lambda _, origin: again[origin]) for one in messages]
    around.pictures.count = sum(1 for _ in _pictures_in(filled))
    return filled


async def _again(
    picture: BinaryImage, origin: Origin, around: Surroundings
) -> BinaryImage | str:
    try:
        if not around.pictures.sees:
            raise ToolFailed("Your model takes no pictures now.")
        content = await _content_of(origin, around)
        if checksum_of(content) != origin.file_checksum:
            raise ToolFailed(f"Another file has the name {origin.file} now.")
        made, data = await opened_picture(around, origin.file, content, origin.page)
    except ToolFailed as error:
        return f"[A picture stood here. {error.message}]"
    if checksum_of(data) != origin.checksum:
        # With another image of the sandbox it can come out in another way.
        _log.warning("A picture is not the same as in an earlier turn.")
    return replace(picture, data=data, media_type=made.kind)


async def _content_of(origin: Origin, around: Surroundings) -> bytes:
    if origin.version is None:
        return await content_at(around, origin.file, origin.place)
    return (await files_of(around).read(origin.file, origin.version)).content


def _pictures_in(messages: list[ModelMessage]) -> Iterator[tuple[BinaryImage, Origin]]:
    for message in messages:
        for part in message.parts:
            for item in _files_in(part):
                origin = origin_of(item)
                if isinstance(item, BinaryImage) and origin is not None:
                    yield item, origin


def _files_in(part: object) -> Sequence[object]:
    if isinstance(part, ToolReturnPart):
        return part.files
    if isinstance(part, UserPromptPart) and not isinstance(part.content, str):
        return part.content
    return ()


def _changed(message: ModelMessage, change: Change) -> ModelMessage:
    """Return a message with something else in the place of each picture."""
    if not isinstance(message, ModelRequest):
        return message

    def item(one: object) -> object:
        origin = origin_of(one)
        if isinstance(one, BinaryImage) and origin is not None:
            return change(one, origin)
        return one

    def part(one: ModelRequestPart) -> ModelRequestPart:
        if isinstance(one, ToolReturnPart | UserPromptPart) and isinstance(
            one.content, list
        ):
            content: Any = [item(each) for each in one.content]
            return replace(one, content=content)
        return one

    return replace(message, parts=[part(one) for one in message.parts])

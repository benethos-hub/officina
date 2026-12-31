"""Saves the files of the project, so that nothing gets lost that others saved."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace
from typing import Final

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_worker.tools.surroundings import (
    Context,
    FileContent,
    FileInList,
    NewVersion,
    OutdatedError,
    ProjectFiles,
    Surroundings,
)

# How often a save is tried anew when somebody saved the file meanwhile.
_TRIES: Final = 3
_NO_FILES: Final = (
    "This worker does not reach the files of the project. Go on without them and say so"
    " in your answer."
)


def files_of(around: Surroundings) -> ProjectFiles:
    """Return the files of the project, or raise ``ToolFailed`` without them."""
    if around.files is None:
        raise ToolFailed(_NO_FILES)
    return around.files


def origin_of(file: FileInList) -> str:
    if file.by_coordinator:
        return "the coordinator"
    return "a person" if file.thread is None else f"the thread {file.thread}"


async def note(around: Surroundings, file: FileContent, asked_for: int | None) -> None:
    """Note that the agent knows a version of a file, unless there is a newer one."""
    if asked_for is not None:
        newest = await files_of(around).newest(file.name)
        if newest is None or newest.version != file.version:
            return
    around.versions[file.name] = file.version


async def save_changed(
    context: Context, name: str, change: Callable[[bytes], bytes]
) -> str:
    """Save what a change makes of the newest version of a file.

    When somebody saves the file meanwhile, the change is made anew on that version.
    """
    around = context.deps
    for _ in range(_TRIES):
        file = await files_of(around).read(name, None)
        new = NewVersion(name, change(file.content), file.version)
        try:
            version = await _save(context, new)
        except OutdatedError:
            continue
        if around.versions.get(name) == file.version:
            # The agent knows the rest of the file too.
            around.versions[name] = version
        return _saved(name, version)
    raise ToolFailed(_busy(name))


async def save_whole(
    context: Context, new: NewVersion, *, in_the_way: bool = False
) -> str:
    """Save a file as a whole, or raise ``ToolFailed`` when something could get lost.

    It holds nothing of the versions before it. ``in_the_way`` says that a fetch would
    take the place of the file.
    """
    around = context.deps
    for _ in range(_TRIES):
        newest = await files_of(around).newest(new.name)
        if newest is not None and not _is_for_a_result(new, newest):
            if await _is_the_same(new, newest, around):
                around.versions[new.name] = newest.version
                return (
                    f"{new.name} holds the same as version {newest.version} in the"
                    " files of the project. So there is no new version."
                )
            if not _may_follow(new, newest, around):
                said = _why_not_saved(new, newest, around.versions.get(new.name))
                if in_the_way:
                    said += " A fetch replaces your file in temp, so rename it first."
                raise ToolFailed(said)
        before = 0 if newest is None else newest.version
        try:
            version = await _save(context, replace(new, made_from=before))
        except OutdatedError:
            # Somebody saved or removed the file at this moment.
            continue
        around.versions[new.name] = version
        return _saved(new.name, version)
    raise ToolFailed(_busy(new.name))


def _is_for_a_result(new: NewVersion, newest: FileInList) -> bool:
    """Say whether an attachment would get the name of a result.

    The server refuses it and says why, so nothing else matters.
    """
    return new.as_attachment and newest.side == FileSide.RESULTS


async def _is_the_same(
    new: NewVersion, newest: FileInList, around: Surroundings
) -> bool:
    """Say whether the newest version has this content already.

    That is so too when a worker was lost right after it saved the file, and the call is
    made again.
    """
    if newest.size != len(new.content):
        return False
    file = await files_of(around).read(newest.name, newest.version)
    return file.content == new.content


def _may_follow(new: NewVersion, newest: FileInList, around: Surroundings) -> bool:
    """Say whether a whole file can come on top of the newest version.

    The agent has to know that one, or both are copies of one file in the repository.
    The repository decides on such a file.
    """
    is_copy = newest.copy_of is not None
    if is_copy and not new.from_workplace:
        # The server refuses it and says why.
        return True
    if is_copy and newest.copy_of == new.copy_of:
        return True
    return around.versions.get(new.name) == newest.version


def _why_not_saved(new: NewVersion, newest: FileInList, known: int | None) -> str:
    said = f"{newest.name} is not saved, so that nothing gets lost."
    if newest.side == FileSide.ATTACHMENTS and not new.as_attachment:
        # On a disk another agent can have saved it at this moment. The server hears of
        # that a little later, so it would not refuse yours.
        return (
            f"{said} It is an attachment of the project, and only the coordinator"
            " changes one. Save yours under another name."
        )
    if known is None:
        return (
            f"{said} The project has version {newest.version} of it, from"
            f" {origin_of(newest)}, and you have not seen that one. If yours is the"
            " next version of the same document, read or fetch that one and keep what"
            " it holds. If you cannot, or if yours is another document, save it under"
            " another name."
        )
    return (
        f"{said} You know version {known} of it. Meanwhile version {newest.version}"
        f" came from {origin_of(newest)}. Read or fetch that one, make your changes in"
        " it and save it. If you cannot, save yours under another name and say so in"
        " your answer."
    )


def _busy(name: str) -> str:
    return f"Others change {name} at this moment. Read it and try it again."


def _saved(name: str, version: int) -> str:
    return f"{name} was saved to the files of the project as version {version}."


async def _save(context: Context, new: NewVersion) -> int:
    """Save the next version of a file and return its number, or raise as the files."""
    holds = context.deps.holds
    # A large file takes a few seconds. The worker does other things meanwhile.
    if holds is not None and await asyncio.to_thread(holds, new.content):
        raise ToolFailed(
            "The file holds the credential for the remote. It is not saved."
        )
    return await files_of(context.deps).save(new)

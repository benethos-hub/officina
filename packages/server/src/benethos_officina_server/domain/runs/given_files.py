"""Give the files that a person sent for a text their place, together with the text.

In a project such a file becomes an attachment. In a chat it belongs to the chat.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import replace
from typing import Final
from uuid import UUID

from benethos_officina_common.messaging.files import FileOfTask, file_in_words
from benethos_officina_common.states import FilePlace
from benethos_officina_common.texts import MAX_FILE_NAME
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.rights import may_use_waiting
from benethos_officina_server.shared.files import GivenFile
from benethos_officina_server.shared.records import (
    Project,
    Run,
    RunOfConsole,
    RunOfThread,
)

# In bytes, over all versions of all files of a project, and over the files of a chat.
MOST_IN_ONE_PLACE: Final = 1_000_000_000
_IS_GONE: Final = (
    "A file for this text is not at the server any more, or another text took it. Send"
    " it again."
)
_ON_DISK: Final = (
    "The files of this project lie on a disk of the workers, and the server cannot"
    " write there. Send the text without files."
)
_TOO_MUCH: Final = (
    f"The files would have more than {MOST_IN_ONE_PLACE // 1_000_000} megabytes"
    " together."
)


class TextFilesError(Exception):
    """A text cannot take its files along. The text of this error says why."""


async def give_to_project(
    data: Transaction,
    project: Project | None,
    file_ids: Sequence[UUID],
    by: UUID | None,
) -> list[GivenFile]:
    """Make files that wait attachments of a locked project, and return them.

    ``by`` is the user who gives them. Raise ``TextFilesError``. A name that is taken
    gets a number.
    """
    if not file_ids:
        return []
    if project is None:
        raise TextFilesError("Only a project or a chat takes files.")
    waiting = await _waiting(data, file_ids, by)
    await _refuse_place(data, project, waiting)
    taken = {one.name for one in await data.files.newest(project.id)}
    given = []
    for file in waiting:
        name = _free(file.name, taken)
        taken.add(name)
        await data.given_files.give(file.id, name, project_id=project.id)
        given.append(_named(file, name))
    return given


async def give_to_chat(
    data: Transaction, chat_id: UUID, file_ids: Sequence[UUID], by: UUID | None
) -> list[GivenFile]:
    """Make files that wait those of a locked chat, as ``give_to_project`` does."""
    if not file_ids:
        return []
    waiting = await _waiting(data, file_ids, by)
    size = await data.given_files.size_in_chat(chat_id)
    if size + sum(one.size for one in waiting) > MOST_IN_ONE_PLACE:
        raise TextFilesError(_TOO_MUCH)
    taken = await data.given_files.names_in_chat(chat_id)
    given = []
    for file in waiting:
        name = _free(file.name, taken)
        taken.add(name)
        await data.given_files.give(file.id, name, chat_id=chat_id)
        given.append(_named(file, name))
    return given


async def put_at_text(
    data: Transaction, run_id: UUID, given: Sequence[GivenFile]
) -> None:
    """Keep that files went along with the task of a run."""
    for place, file in enumerate(given, start=1):
        await data.given_files.put_at_text(file.id, run_id, place, file.named_before)


async def move_to_project(data: Transaction, chat_id: UUID, project: Project) -> None:
    """Make the files of a chat attachments of a project. Both are locked.

    A file keeps its name when the project has none like it. Otherwise it gets one that
    no other file of the chat had, since the talk goes on to name them. Raise
    ``TextFilesError`` when the project cannot take them.
    """
    files = await data.given_files.of_thread(chat_id)
    if not files:
        return
    await _refuse_place(data, project, files)
    taken = {one.name for one in await data.files.newest(project.id)}
    in_chat = {one.name for one in files}
    for file in files:
        name = file.name
        if _is_taken(name, taken):
            name = _free(file.named_before or name, taken | in_chat)
        taken.add(name)
        await data.given_files.give(file.id, name, project_id=project.id)
        if name != file.name:
            await data.given_files.name_before(file.id, file.name)


async def tasks_with_files(
    data: Transaction, thread_id: UUID, runs: Sequence[RunOfConsole]
) -> list[RunOfConsole]:
    """Return runs of a line whose tasks name the files that went along with them."""
    at = files_by_place(await data.given_files.of_thread(thread_id))
    return [
        replace(run, task=with_files(run.task, at.get(run.place, ()))) for run in runs
    ]


async def runs_with_files(data: Transaction, thread_id: UUID) -> list[RunOfThread]:
    """Return the runs of a line with the files that went along with their tasks."""
    at = files_by_place(await data.given_files.of_thread(thread_id))
    return [
        replace(run, attachments=tuple(at.get(run.place or 0, ())))
        for run in await data.runs.read_in_thread(thread_id)
    ]


async def files_of_task(data: Transaction, run: Run) -> tuple[FileOfTask, ...]:
    """Return what a person sent with the task of a run, for its first agent."""
    if run.thread_id is None or run.place is None:
        return ()
    at = files_by_place(await data.given_files.of_thread(run.thread_id))
    return tuple(
        FileOfTask(name=one.name, version=one.version or 1)
        for one in at.get(run.place, ())
    )


def files_by_place(given: Iterable[GivenFile]) -> dict[int, list[GivenFile]]:
    """Return the files of each run of a line, by the place of the run."""
    found: dict[int, list[GivenFile]] = {}
    for file in given:
        if file.run_place is not None:
            found.setdefault(file.run_place, []).append(file)
    return found


def with_files(text: str, given: Sequence[GivenFile]) -> str:
    """Return a text with the names of its files behind it, for an agent."""
    if not given:
        return text
    return f"{text}\n\n{files_in_words(given)}"


def files_in_words(given: Sequence[GivenFile]) -> str:
    """Tell an agent which files went along with a text."""
    return "\n".join(["These files came with it:", *map(_in_words, given)])


def _in_words(file: GivenFile) -> str:
    words = f"- {file_in_words(file.name, file.size)}"
    if file.named_before is None:
        return words
    return f"{words}, which the person knows as {file.named_before}"


async def _waiting(
    data: Transaction, file_ids: Sequence[UUID], by: UUID | None
) -> list[GivenFile]:
    # Two texts that name the same files take them in the same order.
    found = {one: await data.given_files.lock_waiting(one) for one in sorted(file_ids)}
    # One of somebody else is answered like one that is not there.
    waiting = [
        file
        for one in file_ids
        if (file := found[one]) is not None and may_use_waiting(by, file.by_id)
    ]
    if len(waiting) < len(file_ids):
        raise TextFilesError(_IS_GONE)
    return waiting


async def _refuse_place(
    data: Transaction, project: Project, files: Sequence[GivenFile]
) -> None:
    if project.files_at == FilePlace.DISK:
        raise TextFilesError(_ON_DISK)
    size = await data.files.size_of_all(project.id)
    if size + sum(one.size for one in files) > MOST_IN_ONE_PLACE:
        raise TextFilesError(_TOO_MUCH)


def _named(file: GivenFile, name: str) -> GivenFile:
    before = None if name == file.name else file.name
    return replace(file, name=name, version=1, named_before=before)


def _is_taken(name: str, taken: Collection[str]) -> bool:
    """Say whether a name is taken. Capital letters make no other name."""
    return name.lower() in (one.lower() for one in taken)


def _free(name: str, taken: Collection[str]) -> str:
    """Return a name that is not taken. A number goes in front of the ending."""
    if not _is_taken(name, taken):
        return name
    stem, _, ending = name.rpartition(".")
    number = 2
    while _is_taken(found := _numbered(stem, number, ending), taken):
        number += 1
    return found


def _numbered(stem: str, number: int, ending: str) -> str:
    # One character of the stem stays. An ending that leaves no room for it is cut.
    ending = ending[: MAX_FILE_NAME - len(f"-{number}.") - 1]
    behind = f"-{number}.{ending}"
    return stem[: MAX_FILE_NAME - len(behind)].rstrip(".") + behind

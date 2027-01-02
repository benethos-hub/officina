"""Take a chat into a project. It becomes a thread there, with the runs that it has."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.states import ProjectAct, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.projects.opening import (
    free_short_form,
    known,
    refuse_archived,
)
from benethos_officina_server.domain.projects.projects import (
    UnknownProjectError,
    add_project,
    new_project,
    refuse_remote,
)
from benethos_officina_server.domain.rights import (
    NotAllowedError,
    Right,
    Ruling,
    has_right_at,
)
from benethos_officina_server.domain.runs.given_files import move_to_project
from benethos_officina_server.domain.runs.line import ENDS
from benethos_officina_server.shared.chats import Chat
from benethos_officina_server.shared.projects import Thread


class ChatAtWorkError(Exception):
    """A run of the chat works or waits."""


@dataclass(frozen=True)
class ProjectForChat:
    """A project that is entered together with its first thread."""

    name: str
    makes_repository: bool = False
    remote: str | None = None


async def hold_project(
    data: Transaction,
    to: UUID | ProjectForChat,
    by: UUID,
    without_tls: Collection[str],
) -> UUID:
    """Return the project that a chat goes into, held until the end.

    That is done before the chat is held, as everywhere. ``by`` is the user, who takes a
    chat into a project in which ``by`` lets agents work. Raise ``UnknownProjectError``
    for one that ``by`` does not read, ``NotAllowedError`` for one that ``by`` can only
    read, ``ProjectArchivedError``, or ``NameTakenError``, ``RemoteRefusedError`` or
    ``UserGoneError`` for a new one.
    """
    if isinstance(to, ProjectForChat):
        new = new_project(
            to.name, by=by, makes_repository=to.makes_repository, remote=to.remote
        )
        refuse_remote(new, without_tls)
        await add_project(data, new)
        return new.id
    await data.projects.lock(to)
    place = await data.places.of("project", to, by=by)
    ruling = has_right_at(by, Right.OPERATE, place)
    if ruling is Ruling.UNKNOWN:
        raise UnknownProjectError(str(to))
    if not ruling:
        raise NotAllowedError(str(to))
    await refuse_archived(data, to)
    return to


async def move_chat(
    data: Transaction, chat: Chat, project_id: UUID, by: UUID
) -> Thread:
    """Make a thread of a chat. Both the chat and the project are held.

    Raise ``ChatAtWorkError`` while a run of the chat works or waits, and
    ``TextFilesError`` when the project cannot take its files.
    """
    line = await data.runs.of_thread(chat.id)
    if any(run.state not in ENDS for run in line):
        raise ChatAtWorkError(str(chat.id))
    short = await free_short_form(data, project_id, chat.title)
    project = await data.projects.one(project_id)
    if project is None:
        raise UnknownProjectError(str(project_id))
    await move_to_project(data, chat.id, project)
    await data.chats.move(
        chat.id, project_id, short, ThreadKind.WORK, after_run=len(line)
    )
    await data.project_steps.add(project_id, ProjectAct.CHAT_TAKEN_IN, by, chat.title)
    return known(await data.threads.one(chat.id), chat.id)

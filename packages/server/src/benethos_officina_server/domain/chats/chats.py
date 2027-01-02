"""Begin a chat, write into it and read it."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import UTC, datetime, time
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.states import ChatAge, RunState, Whose
from benethos_officina_common.texts import cut_name
from benethos_officina_common.threads import MAX_CHAT_TITLE
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.moving import (
    ChatAtWorkError,
    ProjectForChat,
    hold_project,
    move_chat,
)
from benethos_officina_server.domain.places import need_right
from benethos_officina_server.domain.rights import Right, UserGoneError
from benethos_officina_server.domain.runs.first_agents import (
    add_run,
    chat_partner,
    first_agent,
)
from benethos_officina_server.domain.runs.given_files import (
    give_to_chat,
    put_at_text,
    runs_with_files,
    with_files,
)
from benethos_officina_server.domain.runs.line import (
    Effect,
    begin_in_chat,
    pass_on,
)
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.chats import (
    Chat,
    ChatPage,
    WantedChats,
)
from benethos_officina_server.shared.projects import Thread
from benethos_officina_server.shared.runs import NewRun, RunOfThread

# The layers above take this from here and not from the data.
__all__ = [
    "Chat",
    "ChatAtWorkError",
    "ChatPage",
    "Chats",
    "ProjectForChat",
    "UnknownChatError",
]

# A chat gets a short name of its own when it goes into a project.
_SHORT: Final = "chat"


class UnknownChatError(Exception):
    """There is no chat with this id, or the one who asks does not see it."""


class Chats:
    """What a person does with the chats.

    ``by`` is the user who acts or reads. Each sees the own chats, and those of others
    to which the user has an access. With one to read a user reads the chat, and with
    one to write the user writes into it too. Its owner alone renames and moves it.
    For every other user a chat does not exist. What changes a chat can raise
    ``NotAllowedError``.
    """

    def __init__(
        self,
        database: Database,
        live: Live,
        tasks: Tasks,
        catalog: Catalog,
        without_tls: Collection[str] = (),
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog
        # The hosts whose remotes a new project can reach over plain HTTP.
        self._without_tls = frozenset(without_tls)

    async def begin(self, text: str, files: Sequence[UUID] = (), *, by: UUID) -> Chat:
        """Begin a chat with its first text, which gives it its title.

        ``files`` are the ids of those that go along. Raise ``TextFilesError``, or
        ``UserGoneError``.
        """
        chat_id = uuid4()
        async with self._database.transaction() as data:
            await _hold(data, by)
            await data.chats.add(chat_id, _title_of(text), _SHORT, by)
            chat = await hold_chat(data, chat_id, Right.OWN, by=by)
            run_id, begun = await self._enter(data, chat, text, files, by)
        self._tell(chat)
        await self._pass_on(run_id, begun)
        return chat

    async def write(
        self,
        chat_id: UUID,
        text: str,
        files: Sequence[UUID] = (),
        *,
        by: UUID,
    ) -> UUID:
        """Enter the next text of a person as a run and return its id.

        It waits while another one is at work. Raise ``UnknownChatError``,
        ``UserGoneError``, or ``TextFilesError`` when one of the files cannot go along.
        """
        async with self._database.transaction() as data:
            await _hold(data, by)
            chat = await hold_chat(data, chat_id, Right.OPERATE, by=by)
            run_id, begun = await self._enter(data, chat, text, files, by)
        await self._pass_on(run_id, begun)
        return run_id

    async def one(self, chat_id: UUID, *, by: UUID) -> Chat:
        """Return a chat or raise ``UnknownChatError``."""
        async with self._database.transaction() as data:
            return await _chat_for(data, chat_id, Right.READ, by=by)

    async def page(
        self,
        *,
        whose: Whose = Whose.OWN,
        age: ChatAge | None = None,
        title: str = "",
        day_began: datetime | None = None,
        after: UUID | None = None,
        most: int = 20,
        by: UUID,
    ) -> ChatPage:
        """Return at most so many chats, the one with the newest text first.

        Without ``day_began`` the day of the server counts. ``after`` is the last chat
        that the reader has. Raise ``UnknownChatError`` when there is no such chat.
        """
        wanted = WantedChats(
            day_began=day_began or _midnight(),
            age=age,
            title=title.strip(),
            by=by,
            whose=whose,
        )
        async with self._database.transaction() as data:
            if after is not None and not await data.chats.is_place(after, by):
                raise UnknownChatError(str(after))
            # One more than asked for says whether others follow.
            found = await data.chats.page(wanted, after, most + 1)
            by_age = await data.chats.counts(wanted)
            by_whose = await data.chats.counts_by_whose(wanted)
        return ChatPage(
            chats=found[:most],
            older=len(found) > most,
            by_age=by_age,
            by_whose=by_whose,
        )

    async def runs(self, chat_id: UUID, *, by: UUID) -> list[RunOfThread]:
        """Return the runs of a chat with their answers, in the order of its line."""
        async with self._database.transaction() as data:
            await _chat_for(data, chat_id, Right.READ, by=by)
            return await runs_with_files(data, chat_id)

    async def rename(self, chat_id: UUID, title: str, *, by: UUID) -> Chat:
        """Give a chat another title. Raise ``UnknownChatError``.

        Nothing keeps who does it.
        """
        async with self._database.transaction() as data:
            chat = await hold_chat(data, chat_id, Right.OWN, by=by)
            await data.chats.rename(chat_id, title)
        self._tell(chat)
        return replace(chat, title=title)

    async def move(
        self, chat_id: UUID, to: UUID | ProjectForChat, *, by: UUID
    ) -> Thread:
        """Take a chat into a project, where it is a thread from now on.

        There is no way back. Every access to the chat ends, since those to the project
        say from now on who reads it. The files of the chat become attachments. Raise
        ``UnknownChatError``, and what ``hold_project`` and ``move_chat`` raise.
        """
        async with self._database.transaction() as data:
            project_id = await hold_project(data, to, by, self._without_tls)
            chat = await hold_chat(data, chat_id, Right.OWN, by=by)
            thread = await move_chat(data, chat, project_id, by)
            had_access = await data.chat_members.end_all(chat_id)
        if isinstance(to, ProjectForChat):
            self._live.put(Change("project", project_id=project_id))
        self._live.put(Change("thread", thread_id=chat_id, project_id=project_id))
        for user_id in had_access:
            self._live.end_connections_of(user_id)
        return thread

    async def _enter(
        self,
        data: Transaction,
        chat: Chat,
        text: str,
        files: Sequence[UUID],
        by: UUID,
    ) -> tuple[UUID, tuple[UUID, ...]]:
        """Enter a run at the end of the line. Return it and those that begin now."""
        new = NewRun(
            id=uuid4(),
            task=text,
            state=RunState.WAITING,
            entered_by_id=by,
            thread_id=chat.id,
            place=await data.runs.last_place(chat.id) + 1,
        )
        given = await give_to_chat(data, chat.id, files, by)
        told = with_files(text, given)
        root = first_agent(self._catalog, new.id, told, chat_partner(self._catalog))
        await add_run(data, new, root)
        await put_at_text(data, new.id, given)
        return new.id, await begin_in_chat(data, chat.id)

    async def _pass_on(self, run_id: UUID, begun: tuple[UUID, ...]) -> None:
        effect = Effect(run_changed=True, others=begun)
        await pass_on(effect, run_id, self._tasks, self._live)

    def _tell(self, chat: Chat) -> None:
        self._live.put(Change("thread", thread_id=chat.id))


async def _hold(data: Transaction, by: UUID) -> None:
    """Keep the user who writes from being removed until the text is entered.

    The removal stops what works in the chats, and so does switching the user off. A
    text after it would work for nobody. The user is held before the chat, as both of
    them do it. The owner of a chat that somebody else writes into needs no hold. Both
    hold the chats of that user, and the right is asked for once the chat is held.
    """
    if not await data.users.hold(by):
        raise UserGoneError


async def hold_chat(
    data: Transaction, chat_id: UUID, right: Right, *, by: UUID
) -> Chat:
    """Hold a chat until the end for what a user does with it, and return it.

    Raise ``UnknownChatError``, or ``NotAllowedError`` for a user who reads the chat
    and lacks the right.
    """
    await data.chats.lock(chat_id)
    return await _chat_for(data, chat_id, right, by=by)


async def _chat_for(
    data: Transaction, chat_id: UUID, right: Right, *, by: UUID
) -> Chat:
    access = await need_right(
        data, right, "chat", chat_id, by=by, unknown=UnknownChatError
    )
    chat = await data.chats.one(chat_id)
    if chat is None:
        raise UnknownChatError(str(chat_id))
    return replace(chat, access=access)


def _title_of(text: str) -> str:
    """Return the first line of a text that says something, cut to the size."""
    first = next((line for line in text.splitlines() if line.strip()), text)
    return cut_name(" ".join(first.split()), MAX_CHAT_TITLE)


def _midnight() -> datetime:
    """Return when the day of the server began, in its own zone."""
    today = datetime.now(UTC).astimezone().date()
    return datetime.combine(today, time()).astimezone()

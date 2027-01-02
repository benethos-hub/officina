"""Say who has access to a chat beside its owner, give it and end it."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import UnknownChatError, hold_chat
from benethos_officina_server.domain.errors import AccessRefusedError
from benethos_officina_server.domain.places import need_right
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.users import Member


class ChatMembers:
    """Who has access to the chats. ``by`` is the user who reads or acts.

    The owner of a chat is the user who began it. Everybody with access to it reads who
    else has it. The owner alone changes it.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def of(self, chat_id: UUID, *, by: UUID) -> list[Member]:
        """Return who has access to a chat, or raise ``UnknownChatError``."""
        async with self._database.transaction() as data:
            await need_right(
                data, Right.READ, "chat", chat_id, by=by, unknown=UnknownChatError
            )
            return await data.chat_members.of(chat_id)

    async def give(
        self, chat_id: UUID, to: UUID, access: Access, *, by: UUID
    ) -> Member:
        """Give a user access to a chat, or change the one that the user has.

        Raise ``UnknownChatError``, ``NotAllowedError``, or ``AccessRefusedError`` for
        the owner and for a user who is not there or is switched off.
        """
        async with self._database.transaction() as data:
            # A user is held before a chat, as the removal of one does it.
            is_there = await data.users.hold(to)
            await hold_chat(data, chat_id, Right.OWN, by=by)
            if to == by:
                raise AccessRefusedError("The chat belongs to this user.")
            if not is_there:
                raise AccessRefusedError(
                    "There is no such user, or the user is switched off."
                )
            before = await data.chat_members.one(chat_id, to)
            given = await data.chat_members.give(chat_id, to, access)
        if given != before:
            self._live.put(Change("thread", thread_id=chat_id))
        return given

    async def end(self, chat_id: UUID, user_id: UUID, *, by: UUID) -> None:
        """End the access of a user, and every live connection of that user.

        Nothing happens for a user who has none. Raise ``UnknownChatError``, or
        ``NotAllowedError``.
        """
        async with self._database.transaction() as data:
            await hold_chat(data, chat_id, Right.OWN, by=by)
            had_access = await data.chat_members.end(chat_id, user_id)
        if had_access:
            self._live.put(Change("thread", thread_id=chat_id))
            self._live.end_connections_of(user_id)

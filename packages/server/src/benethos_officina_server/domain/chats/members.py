"""Say who has access to a chat beside its owner, give it and end it."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.chats.chats import UnknownChatError
from benethos_officina_server.domain.errors import AccessRefusedError
from benethos_officina_server.shared.users import Member


class ChatMembers:
    """Who has access to the chats. ``by`` is the user who reads or acts.

    The owner of a chat is the user who began it. Everybody with access to it reads who
    else has it. The owner alone changes it.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of(self, chat_id: UUID, *, by: UUID) -> list[Member]:
        """Return who has access to a chat, or raise ``UnknownChatError``."""
        async with self._database.transaction() as data:
            chat = await data.chats.one(chat_id)
            members = await data.chat_members.of(chat_id)
        with_access = {one.user_id for one in members}
        if chat is None or (by != chat.private_to and by not in with_access):
            raise UnknownChatError(str(chat_id))
        return members

    async def give(
        self, chat_id: UUID, to: UUID, access: Access, *, by: UUID
    ) -> Member:
        """Give a user access to a chat, or change the one that the user has.

        Raise ``UnknownChatError``, or ``AccessRefusedError`` for the owner and for a
        user who is not there or is switched off.
        """
        async with self._database.transaction() as data:
            # A user is held before a chat, as the removal of one does it.
            is_there = await data.users.hold(to)
            await _hold_own(data, chat_id, by)
            if to == by:
                raise AccessRefusedError("The chat belongs to this user.")
            if not is_there:
                raise AccessRefusedError(
                    "There is no such user, or the user is switched off."
                )
            return await data.chat_members.give(chat_id, to, access)

    async def end(self, chat_id: UUID, user_id: UUID, *, by: UUID) -> None:
        """End the access of a user, or raise ``UnknownChatError``.

        Nothing happens for a user who has none.
        """
        async with self._database.transaction() as data:
            await _hold_own(data, chat_id, by)
            await data.chat_members.end(chat_id, user_id)


async def _hold_own(data: Transaction, chat_id: UUID, by: UUID) -> None:
    """Hold a chat until the end, for its owner alone."""
    chat = await data.chats.lock(chat_id)
    if chat is None or chat.private_to != by:
        raise UnknownChatError(str(chat_id))

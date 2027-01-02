"""The requests about who has access to a chat."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException

from benethos_officina_common import members as sent
from benethos_officina_common.users import NamedUser
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.errors import AccessRefusedError
from benethos_officina_server.shared.users import Member
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import UNKNOWN_CHAT, refuse_unknown_chat

_OF_CHAT = "/api/chats/{chat_id}/members"
_ONE_OF_CHAT = _OF_CHAT + "/{user_id}"
_NO_TOKEN: dict[int | str, dict[str, Any]] = {
    403: {"description": "A program with a token does not do this"}
}
_REFUSED: dict[int | str, dict[str, Any]] = {
    409: {"description": "The user is not active, or owns the chat"}
}


def add_member_routes(app: FastAPI, of_chats: ChatMembers) -> None:
    @app.get(_OF_CHAT, responses=UNKNOWN_CHAT | _NO_TOKEN)
    async def list_members_of_chat(chat_id: UUID, by: By) -> sent.MemberList:
        """List who has access to a chat beside its owner, in the order of the names."""
        with _refuse():
            found = await of_chats.of(chat_id, by=by)
        return sent.MemberList(members=[_sent(one) for one in found])

    @app.put(_ONE_OF_CHAT, responses=UNKNOWN_CHAT | _NO_TOKEN | _REFUSED)
    async def give_access_to_chat(
        chat_id: UUID, user_id: UUID, given: sent.GivenAccess, by: By
    ) -> sent.Member:
        """Give another user access to the own chat, or change the one of that user.

        The access puts the chat into the list of that user. It opens nothing more yet.
        """
        with _refuse():
            return _sent(await of_chats.give(chat_id, user_id, given.access, by=by))

    @app.delete(_ONE_OF_CHAT, status_code=204, responses=UNKNOWN_CHAT | _NO_TOKEN)
    async def end_access_to_chat(chat_id: UUID, user_id: UUID, by: By) -> None:
        """End the access of a user to the own chat. One without access stays so."""
        with _refuse():
            await of_chats.end(chat_id, user_id, by=by)


@contextmanager
def _refuse() -> Iterator[None]:
    try:
        with refuse_unknown_chat():
            yield
    except AccessRefusedError as error:
        raise HTTPException(409, str(error)) from None


def _sent(member: Member) -> sent.Member:
    return sent.Member(
        user=NamedUser(id=member.user_id, name=member.name),
        access=member.access,
        shared_at=member.shared_at,
    )

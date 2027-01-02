"""The requests about who has access to a project or a chat."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException

from benethos_officina_common import members as sent
from benethos_officina_common.users import Access, NamedUser
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.errors import (
    AccessRefusedError,
    UnknownProjectError,
)
from benethos_officina_server.domain.projects.members import ProjectMembers
from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.shared.users import Member
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import (
    UNKNOWN_CHAT,
    UNKNOWN_PROJECT,
    refuse_unknown_chat,
    unknown_project,
)

_OF_PROJECT = "/api/projects/{project_id}/members"
_ONE_OF_PROJECT = _OF_PROJECT + "/{user_id}"
_OF_CHAT = "/api/chats/{chat_id}/members"
_ONE_OF_CHAT = _OF_CHAT + "/{user_id}"
_NO_TOKEN: dict[int | str, dict[str, Any]] = {
    403: {"description": "A program with a token does not do this"}
}
_NOT_THE_OWNER: dict[int | str, dict[str, Any]] = {
    403: {"description": "Only the owner does this, and no program with a token"}
}
_REFUSED: dict[int | str, dict[str, Any]] = {
    409: {"description": "The user is not active, or is the owner"}
}


def add_member_routes(
    app: FastAPI, of_projects: ProjectMembers, of_chats: ChatMembers
) -> None:
    _add_those_of_projects(app, of_projects)
    _add_those_of_chats(app, of_chats)


def _add_those_of_projects(app: FastAPI, members: ProjectMembers) -> None:
    @app.get(_OF_PROJECT, responses=UNKNOWN_PROJECT | _NO_TOKEN)
    async def list_members_of_project(project_id: UUID, by: By) -> sent.MemberList:
        """List who has access to a project beside its owner.

        They come in the order of the names.
        """
        with _refuse("project"):
            return _list_sent(await members.of(project_id, by=by))

    @app.put(_ONE_OF_PROJECT, responses=UNKNOWN_PROJECT | _NOT_THE_OWNER | _REFUSED)
    async def give_access_to_project(
        project_id: UUID, user_id: UUID, given: sent.GivenAccess, by: By
    ) -> sent.Member:
        """Give another user access to the own project, or change the one of that user.

        It is to read the project. The server takes no access to write in one yet.
        """
        if given.access != Access.READ:
            raise HTTPException(422, "A project can be shared for reading alone.")
        with _refuse("project"):
            return _sent(await members.give(project_id, user_id, given.access, by=by))

    @app.delete(
        _ONE_OF_PROJECT, status_code=204, responses=UNKNOWN_PROJECT | _NOT_THE_OWNER
    )
    async def end_access_to_project(project_id: UUID, user_id: UUID, by: By) -> None:
        """End the access of a user to the own project. One without access stays so.

        Every live connection of the user closes with a code below 4000, and the user
        can join again.
        """
        with _refuse("project"):
            await members.end(project_id, user_id, by=by)


def _add_those_of_chats(app: FastAPI, members: ChatMembers) -> None:
    @app.get(_OF_CHAT, responses=UNKNOWN_CHAT | _NO_TOKEN)
    async def list_members_of_chat(chat_id: UUID, by: By) -> sent.MemberList:
        """List who has access to a chat beside its owner, in the order of the names."""
        with _refuse("chat"):
            return _list_sent(await members.of(chat_id, by=by))

    @app.put(_ONE_OF_CHAT, responses=UNKNOWN_CHAT | _NOT_THE_OWNER | _REFUSED)
    async def give_access_to_chat(
        chat_id: UUID, user_id: UUID, given: sent.GivenAccess, by: By
    ) -> sent.Member:
        """Give another user access to the own chat, or change the one of that user.

        With `read` that user reads the chat. With `write` the user writes into it too,
        and stops its runs. The chat then stands in the list of that user.
        """
        with _refuse("chat"):
            return _sent(await members.give(chat_id, user_id, given.access, by=by))

    @app.delete(_ONE_OF_CHAT, status_code=204, responses=UNKNOWN_CHAT | _NOT_THE_OWNER)
    async def end_access_to_chat(chat_id: UUID, user_id: UUID, by: By) -> None:
        """End the access of a user to the own chat. One without access stays so.

        Every live connection of the user closes with a code below 4000, and the user
        can join again.
        """
        with _refuse("chat"):
            await members.end(chat_id, user_id, by=by)


@contextmanager
def _refuse(what: str) -> Iterator[None]:
    try:
        with refuse_unknown_chat():
            yield
    except UnknownProjectError:
        raise unknown_project() from None
    except NotAllowedError:
        raise HTTPException(403, f"Only the owner of a {what} shares it.") from None
    except AccessRefusedError as error:
        raise HTTPException(409, str(error)) from None


def _list_sent(members: Iterable[Member]) -> sent.MemberList:
    return sent.MemberList(members=[_sent(one) for one in members])


def _sent(member: Member) -> sent.Member:
    return sent.Member(
        user=NamedUser(id=member.user_id, name=member.name),
        access=member.access,
        shared_at=member.shared_at,
    )

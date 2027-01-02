"""The requests about who has access to a project or a chat."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_client.connection import Connection, body_of, read
from benethos_officina_common.members import GivenAccess, Member, MemberList
from benethos_officina_common.users import Access


class MemberRequests(Connection):
    """Reads who has access to a project or a chat, gives an access and ends it."""

    async def members_of_project(self, project_id: UUID) -> MemberList:
        """Return who has access to a project beside its owner."""
        return await self._members_of(f"projects/{project_id}")

    async def give_access_to_project(
        self, project_id: UUID, user_id: UUID, access: Access
    ) -> Member:
        """Give another user access to the own project.

        The server takes ``Access.READ`` alone so far.
        """
        return await self._give_access(f"projects/{project_id}", user_id, access)

    async def end_access_to_project(self, project_id: UUID, user_id: UUID) -> None:
        """End the access of a user to the own project."""
        await self._end_access(f"projects/{project_id}", user_id)

    async def members_of_chat(self, chat_id: UUID) -> MemberList:
        """Return who has access to a chat beside its owner."""
        return await self._members_of(f"chats/{chat_id}")

    async def give_access_to_chat(
        self, chat_id: UUID, user_id: UUID, access: Access
    ) -> Member:
        """Give another user access to the own chat, or change the one they have."""
        return await self._give_access(f"chats/{chat_id}", user_id, access)

    async def end_access_to_chat(self, chat_id: UUID, user_id: UUID) -> None:
        """End the access of a user to the own chat."""
        await self._end_access(f"chats/{chat_id}", user_id)

    async def _members_of(self, place: str) -> MemberList:
        return read(MemberList, await self._ask("GET", f"/api/{place}/members"))

    async def _give_access(self, place: str, user_id: UUID, access: Access) -> Member:
        path = f"/api/{place}/members/{user_id}"
        body = body_of(GivenAccess, access=access)
        return read(Member, await self._ask("PUT", path, body))

    async def _end_access(self, place: str, user_id: UUID) -> None:
        await self._ask("DELETE", f"/api/{place}/members/{user_id}")

"""The requests that are about the chats."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from benethos_officina_client.connection import Connection, body_of, read, sent
from benethos_officina_common.lists import ChatPage
from benethos_officina_common.runs import Run
from benethos_officina_common.states import ChatAge, Whose
from benethos_officina_common.threads import (
    Chat,
    ChatChange,
    MoveOfChat,
    ProjectForChat,
    TextForChat,
    Thread,
)


class ChatRequests(Connection):
    """Reads the chats and writes into them."""

    async def chats(
        self,
        *,
        whose: Whose = Whose.OWN,
        age: ChatAge | None = None,
        title: str = "",
        day_began: datetime | None = None,
        after: UUID | None = None,
        most: int = 20,
    ) -> ChatPage:
        """Return chats, the one with the newest text of a person first.

        They are the own ones, or those of others to which the user has access.
        ``title`` is a part of the title. ``day_began`` is when the day of the reader
        began, with a zone. Those behind the chat ``after`` follow it.
        """
        query: dict[str, str | int] = {"whose": whose, "title": title, "most": most}
        given = {"age": age, "after": after}
        query |= {name: str(one) for name, one in given.items() if one is not None}
        if day_began is not None:
            query["day_began"] = day_began.isoformat()
        return read(ChatPage, await self._ask("GET", "/api/chats", None, **query))

    async def begin_chat(self, text: str, attachments: Sequence[UUID] = ()) -> Chat:
        """Begin a chat with its first text, which gives it its title.

        ``attachments`` are ids that ``send_file`` returned.
        """
        body = body_of(TextForChat, text=text, attachments=tuple(attachments))
        return read(Chat, await self._ask("POST", "/api/chats", body))

    async def chat(self, chat_id: UUID) -> Chat:
        """Return a chat with all its runs, the oldest first."""
        return read(Chat, await self._ask("GET", f"/api/chats/{chat_id}"))

    async def rename_chat(self, chat_id: UUID, title: str) -> Chat:
        body = body_of(ChatChange, title=title)
        answer = await self._ask("PATCH", f"/api/chats/{chat_id}", body)
        return read(Chat, answer)

    async def write_into_chat(
        self, chat_id: UUID, text: str, attachments: Sequence[UUID] = ()
    ) -> Run:
        """Enter the next text. It waits while the agent answers."""
        body = body_of(TextForChat, text=text, attachments=tuple(attachments))
        answer = await self._ask("POST", f"/api/chats/{chat_id}/runs", body)
        return read(Run, answer)

    async def move_chat(self, chat_id: UUID, to: UUID | ProjectForChat) -> Thread:
        """Take a chat into a project that is there, or into a new one.

        It is a thread there, with the same id. There is no way back.
        """
        if isinstance(to, ProjectForChat):
            move = MoveOfChat(new_project=to)
        else:
            move = MoveOfChat(project_id=to)
        path = f"/api/chats/{chat_id}/move"
        answer = await self._ask("POST", path, sent(move))
        return read(Thread, answer)

"""The requests for the chats of persons with an agent."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import AwareDatetime

from benethos_officina_common.api import Chat, ChatChange, Run, TextForChat
from benethos_officina_common.lists import ChatPage, ChatsInPage
from benethos_officina_common.states import ChatAge
from benethos_officina_common.texts import Name
from benethos_officina_server.domain.chats.chats import Chats, UnknownChatError
from benethos_officina_server.domain.runs.reading import Reader
from benethos_officina_server.web.answers import (
    chat_page_sent,
    chat_sent,
    run_sent,
)
from benethos_officina_server.web.origin import refuse_other_sites

_CHANGES = [Depends(refuse_other_sites)]
_UNKNOWN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown chat"}}


def add_chat_routes(app: FastAPI, reader: Reader, chats: Chats) -> None:
    """Add the requests that read chats and write into them."""

    @app.get("/api/chats", responses=_UNKNOWN)
    async def page_chats(
        age: ChatAge | None = None,
        title: Annotated[Name, Query()] = "",
        day_began: AwareDatetime | None = None,
        after: UUID | None = None,
        most: ChatsInPage = 20,
    ) -> ChatPage:
        """List chats, the one with the newest text of a person first.

        `title` is a part of the title. `day_began` is when the day of the reader
        began. `week` holds the last seven days, today included. `after` is the id of
        the last chat that the reader has.
        """
        with _refuse_unknown():
            page = await chats.page(
                age=age, title=title, day_began=day_began, after=after, most=most
            )
        return chat_page_sent(page)

    @app.post("/api/chats", status_code=201, dependencies=_CHANGES)
    async def begin_chat(new: TextForChat) -> Chat:
        """Begin a chat with its first text. Its first line becomes the title."""
        chat = await chats.begin(new.text)
        return chat_sent(chat, await chats.runs(chat.id))

    @app.get("/api/chats/{chat_id}", responses=_UNKNOWN)
    async def read_chat(chat_id: UUID) -> Chat:
        with _refuse_unknown():
            return chat_sent(await chats.one(chat_id), await chats.runs(chat_id))

    @app.patch("/api/chats/{chat_id}", dependencies=_CHANGES, responses=_UNKNOWN)
    async def rename_chat(chat_id: UUID, change: ChatChange) -> Chat:
        """Give a chat another title."""
        with _refuse_unknown():
            chat = await chats.rename(chat_id, change.title)
            return chat_sent(chat, await chats.runs(chat_id))

    @app.post(
        "/api/chats/{chat_id}/runs",
        status_code=201,
        dependencies=_CHANGES,
        responses=_UNKNOWN,
    )
    async def write_into_chat(chat_id: UUID, new: TextForChat) -> Run:
        """Enter the next text of a person. It waits while the agent answers."""
        with _refuse_unknown():
            run_id = await chats.write(chat_id, new.text)
        return run_sent(await reader.run(run_id))


@contextmanager
def _refuse_unknown() -> Iterator[None]:
    try:
        yield
    except UnknownChatError:
        raise HTTPException(404, "There is no chat with this id.") from None

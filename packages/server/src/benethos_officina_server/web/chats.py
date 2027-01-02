"""The requests for the chats of persons with an agent."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from pydantic import AwareDatetime

from benethos_officina_common.lists import ChatPage, ChatsInPage
from benethos_officina_common.runs import Run
from benethos_officina_common.states import ChatAge
from benethos_officina_common.texts import Name
from benethos_officina_common.threads import (
    Chat,
    ChatChange,
    MoveOfChat,
    TextForChat,
    Thread,
)
from benethos_officina_server.domain.chats.chats import (
    ChatAtWorkError,
    Chats,
    ProjectForChat,
    UnknownChatError,
)
from benethos_officina_server.domain.projects.opening import ProjectArchivedError
from benethos_officina_server.domain.projects.projects import (
    NameTakenError,
    RemoteRefusedError,
    UnknownProjectError,
)
from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.domain.runs.reading import Reader
from benethos_officina_server.web.answers import (
    chat_page_sent,
    chat_sent,
    run_sent,
    thread_sent,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import (
    refuse_gone,
    refuse_waiting_files,
    unknown_project,
)

_UNKNOWN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown chat"}}
_REFUSED: dict[int | str, dict[str, Any]] = {
    409: {"description": "A file cannot go along"}
}


# The server takes days off this time, and a time has its limits.
DayBegan = Annotated[
    AwareDatetime | None,
    Query(ge=datetime(2000, 1, 1, tzinfo=UTC), le=datetime(9000, 1, 1, tzinfo=UTC)),
]


def add_chat_routes(app: FastAPI, reader: Reader, chats: Chats) -> None:
    """Add the requests that read chats and write into them."""

    @app.get("/api/chats", responses=_UNKNOWN)
    async def page_chats(
        by: By,
        age: ChatAge | None = None,
        title: Annotated[Name, Query()] = "",
        day_began: DayBegan = None,
        after: UUID | None = None,
        most: ChatsInPage = 20,
    ) -> ChatPage:
        """List the own chats, the one with the newest text of a person first.

        For the chat of another user every request answers that there is none.

        `title` is a part of the title. `day_began` is when the day of the reader
        began. `week` holds the last seven days, today included. `after` is the id of
        the last chat that the reader has.
        """
        with _refuse_unknown():
            page = await chats.page(
                age=age,
                title=title,
                day_began=day_began,
                after=after,
                most=most,
                by=by,
            )
        return chat_page_sent(page)

    @app.post("/api/chats", status_code=201, responses=_REFUSED)
    async def begin_chat(new: TextForChat, by: By) -> Chat:
        """Begin a chat with its first text. Its first line becomes the title."""
        with refuse_gone(), refuse_waiting_files():
            chat = await chats.begin(new.text, new.attachments, by=by)
        return chat_sent(chat, await chats.runs(chat.id, by=by))

    @app.get("/api/chats/{chat_id}", responses=_UNKNOWN)
    async def read_chat(chat_id: UUID, by: By) -> Chat:
        with _refuse_unknown():
            chat = await chats.one(chat_id, by=by)
            return chat_sent(chat, await chats.runs(chat_id, by=by))

    @app.patch("/api/chats/{chat_id}", responses=_UNKNOWN)
    async def rename_chat(chat_id: UUID, change: ChatChange, by: By) -> Chat:
        """Give a chat another title."""
        with _refuse_unknown():
            chat = await chats.rename(chat_id, change.title, by=by)
            return chat_sent(chat, await chats.runs(chat_id, by=by))

    @app.post(
        "/api/chats/{chat_id}/move",
        responses={
            403: {"description": "The project belongs to another user"},
            404: {"description": "Unknown chat or project"},
            409: {"description": "The chat cannot go into this project now"},
        },
    )
    async def move_chat(chat_id: UUID, move: MoveOfChat, by: By) -> Thread:
        """Take a chat into a project. It is a thread there, with the same id.

        The user has to own the project. There is no way back. The server refuses it
        while a run of the chat works or waits.
        """
        with refuse_gone(), _refuse_unknown(), _refuse_move(), refuse_waiting_files():
            return thread_sent(await chats.move(chat_id, _goal_of(move), by=by))

    @app.post(
        "/api/chats/{chat_id}/runs", status_code=201, responses=_UNKNOWN | _REFUSED
    )
    async def write_into_chat(chat_id: UUID, new: TextForChat, by: By) -> Run:
        """Enter the next text of a person. It waits while the agent answers."""
        with refuse_gone(), _refuse_unknown(), refuse_waiting_files():
            run_id = await chats.write(chat_id, new.text, new.attachments, by=by)
        return run_sent(await reader.run(run_id, by=by))


def _goal_of(move: MoveOfChat) -> UUID | ProjectForChat:
    new = move.new_project
    if new is not None:
        return ProjectForChat(new.name, new.makes_repository, new.remote)
    if move.project_id is None:  # pragma: no cover
        raise ValueError("The contract asks for one of the two.")
    return move.project_id


@contextmanager
def _refuse_move() -> Iterator[None]:
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except NotAllowedError:
        raise HTTPException(
            403, "Only the owner of a project takes a chat into it."
        ) from None
    except ProjectArchivedError:
        raise HTTPException(409, "The project is archived. It takes no chat.") from None
    except NameTakenError as error:
        raise HTTPException(409, f"You have a project with the name {error}.") from None
    except RemoteRefusedError as error:
        raise HTTPException(422, str(error)) from None
    except ChatAtWorkError:
        raise HTTPException(
            409, "A run of the chat works or waits. Wait for its answer or stop it."
        ) from None


@contextmanager
def _refuse_unknown() -> Iterator[None]:
    try:
        yield
    except UnknownChatError:
        raise HTTPException(404, "There is no chat with this id.") from None

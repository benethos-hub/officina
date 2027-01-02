"""What the domain refuses, as the answer that a person reads."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Final

from fastapi import HTTPException, WebSocket

from benethos_officina_server.domain.chats.chats import UnknownChatError
from benethos_officina_server.domain.copies import NoWorkplaceAboveError
from benethos_officina_server.domain.memory import by_person
from benethos_officina_server.domain.memory.stories import UnknownPointError
from benethos_officina_server.domain.projects.files import (
    FileRefusedError,
    UnknownFileError,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.projects.results import (
    ResultNotTakenError,
    ResultNotWaitingError,
    StartStaysError,
    ThreadOpenError,
)
from benethos_officina_server.domain.projects.threads import (
    ConsoleError,
    ProjectArchivedError,
    ResultOnItsWayError,
    ShortTakenError,
    ThreadAtWorkError,
    ThreadClosedError,
    UnknownThreadError,
)
from benethos_officina_server.domain.rights import UserGoneError
from benethos_officina_server.domain.runs.first_agents import (
    NotForAThreadError,
    UnknownTypeError,
)
from benethos_officina_server.domain.runs.given_files import TextFilesError

UNKNOWN_PROJECT: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project"}
}
UNKNOWN_CHAT: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown chat"}}
# What is said to one who lost a right after the server had asked for it.
NO_MORE: Final = "You may not do this any more."
# A live connection closes with this and the status that a request would get.
_OF_LIVE: Final = 4000


def wrong_fields(problems: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Name the fields that are wrong. What was sent can be a secret."""
    told = ("type", "loc", "msg")
    return [{name: one[name] for name in told} for one in problems]


async def close_live(websocket: WebSocket, status: int, reason: str) -> None:
    """Close a live connection as a request with that status would be refused.

    A browser is told the reason only when the connection was accepted before.
    """
    await websocket.close(_OF_LIVE + status, reason)


@contextmanager
def refuse_gone() -> Iterator[None]:
    """Refuse a user who was removed or switched off while the request came in."""
    try:
        yield
    except UserGoneError:
        raise HTTPException(401, "Nobody is signed in.") from None


@contextmanager
def refuse_waiting_files() -> Iterator[None]:
    """Refuse a text whose files cannot go along, with the reason."""
    try:
        yield
    except TextFilesError as error:
        raise HTTPException(409, str(error)) from None


def unknown_project() -> HTTPException:
    return HTTPException(404, "There is no project with this id.")


@contextmanager
def refuse_unknown_chat() -> Iterator[None]:
    try:
        yield
    except UnknownChatError:
        raise HTTPException(404, "There is no chat with this id.") from None


@contextmanager
def refuse_unknown_type() -> Iterator[None]:
    """Refuse a run whose first agent cannot have the type that was named."""
    try:
        yield
    except UnknownTypeError:
        raise HTTPException(422, "There is no such agent type.") from None
    except NotForAThreadError:
        raise HTTPException(
            422, "An agent of this type does not work in a thread."
        ) from None
    except NoWorkplaceAboveError:
        raise HTTPException(
            422, "An agent of this type works in the workplace of its parent."
        ) from None


@contextmanager
def refuse_threads() -> Iterator[None]:
    """Refuse what the threads do not take, with a reason."""
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownThreadError:
        raise HTTPException(404, "There is no thread with this id.") from None
    except ShortTakenError:
        raise HTTPException(
            409, "Another thread of the project has this short form."
        ) from None
    except ProjectArchivedError:
        raise HTTPException(409, "The project is archived. It takes no task.") from None
    except ThreadClosedError:
        raise HTTPException(
            409, "The thread is closed. It takes a task once somebody opens it again."
        ) from None
    except ThreadAtWorkError:
        raise HTTPException(
            409, "A run of the thread works or waits, so its result is not final."
        ) from None
    except ThreadOpenError:
        raise HTTPException(
            409, "The thread is open. Close it to bring its result in."
        ) from None
    except StartStaysError:
        raise HTTPException(
            409,
            "The project does not move the branch that its threads start from, and it"
            " names no Git server for a request to merge.",
        ) from None
    except (
        ConsoleError,
        ResultNotTakenError,
        ResultNotWaitingError,
        ResultOnItsWayError,
    ) as error:
        raise HTTPException(409, str(error)) from None


@contextmanager
def refuse_project_files() -> Iterator[None]:
    """Turn what the files of a project raise into an answer."""
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownFileError:
        raise HTTPException(404, "The project has no such file.") from None
    except FileRefusedError as error:
        raise HTTPException(409, str(error)) from None


@contextmanager
def refuse_points() -> Iterator[None]:
    """Refuse what the memory of a project does not take, with a reason."""
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownPointError:
        raise HTTPException(404, "There is no point with this number.") from None
    except by_person.PointRefusedError as error:
        raise HTTPException(409, str(error)) from None

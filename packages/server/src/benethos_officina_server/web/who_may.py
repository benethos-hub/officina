"""Ask in one place in front of every path whether the one who asks may.

``paths.py`` names the right that each path needs. A path that names none is refused.

This is a layer and no dependency of the application. The framework reads the body of a
request before it asks a dependency. So it would first judge what a stranger sends, and
wait for it. It would also refuse a live connection before it is accepted, and then a
browser is not told why.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Annotated, Any, Final, NamedTuple
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.routing import Match, Router
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket

from benethos_officina_common.texts import MAX_NUMBER
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.rights import Right, Ruling, has_right
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.shared.places import Thing
from benethos_officina_server.web.asking import ONLY_AN_ADMINISTRATOR
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.refusals import close_live, wrong_fields

_log = logging.getLogger(__name__)

# What the id in a path stands for, and what is said when nothing has it. Who does not
# see the thing is told the same.
THINGS: Final[Mapping[str, tuple[Thing, str]]] = {
    "project_id": ("project", "There is no project with this id."),
    "thread_id": ("thread", "There is no thread with this id."),
    "chat_id": ("chat", "There is no chat with this id."),
    "run_id": ("run", "There is no run with this id."),
    "agent_id": ("agent", "There is no agent with this id."),
    "number": ("point", "There is no point with this number."),
    "file_id": ("file", "There is no file with this id."),
}
# What is said to one who sees the thing and may not do this with it.
_REFUSED: Final[Mapping[Right, str]] = {
    Right.OPERATE: "You may only read this.",
    Right.OWN: "Only the owner does this.",
    Right.ADMINISTER: ONLY_AN_ADMINISTRATOR,
}
# The routes read an id in the same way.
_ID: Final[TypeAdapter[Any]] = TypeAdapter(UUID)
_NUMBER: Final[TypeAdapter[Any]] = TypeAdapter(
    Annotated[int, Field(ge=1, le=MAX_NUMBER)]
)


class _Refusal(NamedTuple):
    status: int
    # A text, or the field of the path that holds no id.
    detail: str | list[dict[str, Any]]


class WhoMay:
    """Refuses a request when the one who asks lacks the right that its path needs.

    What it lets through finds its project or its chat in ``state.place``.
    """

    def __init__(self, app: ASGIApp, router: Router, places: Places) -> None:
        self._app = app
        self._router = router
        self._places = places

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        refusal = None
        if scope["type"] in {"http", "websocket"}:
            refusal = await self._refusal(scope)
        if refusal is None:
            await self._app(scope, receive, send)
        elif scope["type"] == "http":
            answer = JSONResponse({"detail": refusal.detail}, refusal.status)
            await answer(scope, receive, send)
        else:
            detail = refusal.detail
            reason = detail if isinstance(detail, str) else "The address holds no id."
            websocket = WebSocket(scope, receive, send)
            await websocket.accept()
            await close_live(websocket, refusal.status, reason)

    async def _refusal(self, scope: Scope) -> _Refusal | None:
        found = self._path_of(scope)
        if found is None:
            # The application says that there is no such path, or no such method.
            return None
        path, given = found
        needs = PATHS.get(path)
        if needs is None:
            _log.error("%s names no right", path)
            return _Refusal(403, "Nobody may do this.")
        if needs.right == Right.NOTHING:
            return None
        connection = HTTPConnection(scope)
        asks: SignedIn | None = connection.state.signed_in
        if asks is None:
            return _Refusal(401, "Nobody is signed in.")
        if asks.session_id is None and not needs.token:
            return _Refusal(403, "A token does not reach this.")
        return await self._at_its_place(connection, asks, needs.right, given)

    async def _at_its_place(
        self,
        connection: HTTPConnection,
        asks: SignedIn,
        right: Right,
        given: Mapping[str, Any],
    ) -> _Refusal | None:
        """Ask for a right, at the project or the chat behind the id of the path."""
        place, unknown = None, "Not Found"
        name = next((one for one in given if one in THINGS), None)
        if name is not None:
            thing, unknown = THINGS[name]
            try:
                kind = _NUMBER if thing == "point" else _ID
                id_ = kind.validate_python(given[name])
            except ValidationError as error:
                told = [{**one, "loc": ("path", name)} for one in error.errors()]
                return _Refusal(422, wrong_fields(told))
            place = await self._places.of(thing, id_, by=asks.user.id)
        connection.state.place = place
        match has_right(asks.user, right, place):
            case Ruling.ALLOWED:
                return None
            case Ruling.REFUSED:
                return _Refusal(403, _REFUSED[right])
            case Ruling.UNKNOWN:
                return _Refusal(404, unknown)

    def _path_of(self, scope: Scope) -> tuple[str, Mapping[str, Any]] | None:
        """Return the path of a request as the list names it, and what it was given."""
        method = scope.get("method", "LIVE")
        if method == "HEAD":
            # The framework answers it with what answers ``GET``.
            method = "GET"
            scope = {**scope, "method": method}
        for route in self._router.routes:
            match, found = route.matches(scope)
            if match == Match.FULL:
                # What has no path of its own is not in the list.
                return f"{method} {getattr(route, 'path', '')}", found["path_params"]
        return None

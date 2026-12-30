"""Find out who asks, in one place in front of every path.

Nothing answers without a user but the paths in ``OPEN``. That holds for a path that
does not exist too, so the answer does not tell which ones there are.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass

from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from benethos_officina_server.domain.users.sessions import Sessions, SignedIn
from benethos_officina_server.web.origin import is_own_page, names_own_page

# The paths of the sign-in itself.
OPEN = frozenset((method, "/api/session") for method in ("GET", "POST", "DELETE"))
# What works before a one-time password was changed.
_WITH_A_PASSWORD_DUE = OPEN | {("PUT", "/api/me/password")}
_READS = frozenset({"GET", "HEAD", "OPTIONS"})

# A page sends it with a request that no person caused. It is no use of the session.
FOLLOWS = "Officina-Follows"
# The code of a live connection without a session. A browser is told it only when the
# connection was accepted before.
SESSION_ENDED = 4401


@dataclass(frozen=True)
class SignIn:
    """How the server knows its users."""

    sessions: Sessions
    # The name of the cookie. A browser does not keep the cookies of two ports apart,
    # so the name has to.
    cookie: str
    # Whether every path asks for a user. It goes away once all of them do.
    required: bool
    # How often a live connection looks whether its session still counts, in seconds.
    looks_every: float = 30.0


class WhoAsks:
    """Notes in ``state.signed_in`` who asks, or refuses the request."""

    def __init__(self, app: ASGIApp, sign_in: SignIn) -> None:
        self._app = app
        self._sign_in = sign_in

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            connection = HTTPConnection(scope)
            signed_in = await self._who(
                connection, used=FOLLOWS not in connection.headers
            )
            connection.state.signed_in = signed_in
            refusal = self._refusal(connection, signed_in)
            await (refusal or self._app)(scope, receive, send)
        elif scope["type"] == "websocket" and self._sign_in.required:
            await self._follow(scope, receive, send)
        else:
            await self._app(scope, receive, send)

    async def _who(self, connection: HTTPConnection, *, used: bool) -> SignedIn | None:
        secret = connection.cookies.get(self._sign_in.cookie)
        if not secret:
            return None
        return await self._sign_in.sessions.find(secret, used=used)

    def _refusal(
        self, connection: HTTPConnection, signed_in: SignedIn | None
    ) -> JSONResponse | None:
        method, path = connection.scope["method"], connection.scope["path"]
        required = self._sign_in.required
        if signed_in is None:
            if required and (method, path) not in OPEN:
                return _refused(401, "Nobody is signed in.")
            return None
        # The browser adds the cookie by itself. So the request has to say that a page
        # of this server sent it.
        if method not in _READS and not names_own_page(connection):
            return _refused(403, "The request does not name this server as its origin.")
        due = signed_in.password_due and (method, path) not in _WITH_A_PASSWORD_DUE
        if required and due:
            return _refused(403, "The one-time password has to be changed first.")
        return None

    async def _follow(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Let a live connection live as long as its session."""
        connection = HTTPConnection(scope)
        if not is_own_page(connection):
            await receive()
            await send({"type": "websocket.close"})
            return
        signed_in = await self._who(connection, used=False)
        if signed_in is None or signed_in.password_due:
            await receive()
            await send({"type": "websocket.accept"})
            await send({"type": "websocket.close", "code": SESSION_ENDED})
            return
        connection.state.signed_in = signed_in
        answering = asyncio.ensure_future(self._app(scope, receive, send))
        ending = asyncio.ensure_future(self._until_it_ends(connection))
        try:
            await asyncio.wait({answering, ending}, return_when=asyncio.FIRST_COMPLETED)
            if answering.done():
                await answering
                return
        finally:
            answering.cancel()
            ending.cancel()
            await asyncio.gather(answering, ending, return_exceptions=True)
        await ending
        # The other side can be gone by now.
        with suppress(OSError):
            await send({"type": "websocket.close", "code": SESSION_ENDED})

    async def _until_it_ends(self, connection: HTTPConnection) -> None:
        while await self._who(connection, used=False) is not None:
            await asyncio.sleep(self._sign_in.looks_every)


def _refused(status: int, reason: str) -> JSONResponse:
    return JSONResponse({"detail": reason}, status)

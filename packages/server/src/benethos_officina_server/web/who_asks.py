"""Find out who asks, in one place in front of every path.

Nothing answers without a user but the paths in ``OPEN``. That holds for a path that
does not exist too, so the answer does not tell which ones there are.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass

from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from benethos_officina_server.domain.users.brakes import TooManyTriesError
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.domain.users.tokens import TokenRefusedError
from benethos_officina_server.web.origin import (
    is_own_page,
    names_own_page,
    over_tls,
)

_log = logging.getLogger(__name__)

# The paths of the sign-in itself.
OPEN = frozenset(
    {(method, "/api/session") for method in ("GET", "POST", "DELETE")}
    | {("POST", "/api/session/second-factor")}
    | {("POST", "/api/session/second-factor/passkey")}
)
# What works before a one-time password was changed.
_WITH_A_PASSWORD_DUE = OPEN | {("PUT", "/api/me/password")}
# What is about the users, with everything below it. A program with a token does not
# reach it. It learns whose token it has all the same.
_ABOUT_USERS = ("/api/me", "/api/users", "/api/sign-ins")
_WITH_A_TOKEN = frozenset({("GET", "/api/me")})
# What every agent of every project is told, and to whom a project belongs. A program
# reads both and changes neither.
_WITHOUT_A_TOKEN = (
    ("PUT", re.compile(r"/api/settings")),
    ("PUT", re.compile(r"/api/projects/[^/]+/owner")),
)
# More than an IPv6 address with the name of its network takes.
_LONGEST_ADDRESS = 64
# A browser takes a cookie with this name from the server itself over HTTPS alone. The
# server of a neighbouring name cannot set it.
_SET_HERE_ALONE = "__Host-"
_READS = frozenset({"GET", "HEAD", "OPTIONS"})

# A page sends it with a request that no person caused. It is no use of the session.
FOLLOWS = "Officina-Follows"
# The code of a live connection without a session. A browser is told it only when the
# connection was accepted before.
SESSION_ENDED = 4401
# So many looks in a row can fail before a live connection counts as ended. Nobody can
# say by then whether its session still holds.
_MOST_FAILED_LOOKS = 5


@dataclass(frozen=True)
class SignIn:
    """How the server knows its users."""

    entrance: Entrance
    # The name of the cookie. A browser does not keep the cookies of two ports apart,
    # so the name has to. Over HTTPS it begins with ``_SET_HERE_ALONE``.
    cookie: str
    # How often a live connection looks whether its session still counts, in seconds.
    looks_every: float = 30.0

    def cookie_for(self, connection: HTTPConnection) -> str:
        """Return the name of the cookie at the address that is asked."""
        return (
            f"{_SET_HERE_ALONE}{self.cookie}" if over_tls(connection) else self.cookie
        )

    def secret_in(self, connection: HTTPConnection) -> str | None:
        """Return the secret of the session that a browser came with.

        The name has to be the same to the letter. The reader of the framework cuts
        more than spaces off, and so would take a cookie that somebody else set.
        """
        wanted = self.cookie_for(connection)
        for header in connection.headers.getlist("cookie"):
            for one in header.split(";"):
                name, _, value = one.strip(" \t").partition("=")
                if name == wanted and value:
                    return value
        return None


class WhoAsks:
    """Notes in ``state.signed_in`` who asks, or refuses the request."""

    def __init__(self, app: ASGIApp, sign_in: SignIn) -> None:
        self._app = app
        self._sign_in = sign_in

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            connection = HTTPConnection(scope)
            refusal: JSONResponse | None = None
            try:
                signed_in = await self._who(connection)
            except TokenRefusedError:
                refusal = _refused(401, "The token does not hold.")
            except TooManyTriesError as error:
                after = {"Retry-After": str(error.seconds)}
                refusal = _refused(429, str(error), after)
            else:
                connection.state.signed_in = signed_in
                refusal = self._refusal(connection, signed_in)
            await (refusal or self._app)(scope, receive, send)
        elif scope["type"] == "websocket":
            await self._follow(scope, receive, send)
        else:
            await self._app(scope, receive, send)

    async def _who(self, connection: HTTPConnection) -> SignedIn | None:
        """Return who asks. With a token the cookie does not matter."""
        value = _token_in(connection)
        if value is None:
            used = FOLLOWS not in connection.headers
            return await self._with_session(connection, used=used)
        tokens = self._sign_in.entrance.tokens
        user = await tokens.user_behind(value, address_of(connection))
        return SignedIn(None, user, password_due=False)

    async def _with_session(
        self, connection: HTTPConnection, *, used: bool
    ) -> SignedIn | None:
        secret = self._sign_in.secret_in(connection)
        if not secret:
            return None
        return await self._sign_in.entrance.sessions.find(secret, used=used)

    def _refusal(
        self, connection: HTTPConnection, signed_in: SignedIn | None
    ) -> JSONResponse | None:
        method, path = connection.scope["method"], connection.scope["path"]
        # This holds for the open paths too, and for a program with a token.
        if method not in _READS and not is_own_page(connection):
            return _refused(403, "The page of another site cannot do this.")
        if signed_in is None:
            if (method, path) in OPEN:
                return None
            return _refused(401, "Nobody is signed in.")
        if signed_in.session_id is None:
            if _is_closed_to_tokens(method, path):
                return _refused(403, "A token does not reach this.")
            return None
        # The browser adds the cookie by itself. So the request has to say that a page
        # of this server sent it.
        if method not in _READS and not names_own_page(connection):
            return _refused(403, "The request does not name this server as its origin.")
        if signed_in.password_due and (method, path) not in _WITH_A_PASSWORD_DUE:
            return _refused(403, "The one-time password has to be changed first.")
        return None

    async def _follow(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Let a live connection live as long as its session."""
        connection = HTTPConnection(scope)
        if not is_own_page(connection):
            await receive()
            await send({"type": "websocket.close"})
            return
        value = _token_in(connection)
        try:
            signed_in = (
                await self._with_session(connection, used=False)
                if value is None
                else await self._who(connection)
            )
        except (TokenRefusedError, TooManyTriesError):
            signed_in = None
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
        failed = 0
        while failed < _MOST_FAILED_LOOKS:
            try:
                if not await self._still_counts(connection):
                    return
                failed = 0
            except Exception as error:
                failed += 1
                what = type(error).__name__
                _log.warning("A look at a session failed: %s", what)
            await asyncio.sleep(self._sign_in.looks_every)

    async def _still_counts(self, connection: HTTPConnection) -> bool:
        value = _token_in(connection)
        if value is None:
            return await self._with_session(connection, used=False) is not None
        return await self._sign_in.entrance.tokens.user_of(value) is not None


def address_of(connection: HTTPConnection) -> str:
    """Return the address that a request came from.

    A proxy can say it, and then it can be any text. It is stored and kept in memory.
    """
    if connection.client is None:
        return "unknown"
    return connection.client.host[:_LONGEST_ADDRESS]


def _token_in(connection: HTTPConnection) -> str | None:
    """Return the token of a request. One in the address is none, since logs keep it."""
    scheme, _, value = connection.headers.get("authorization", "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" else None


def _is_closed_to_tokens(method: str, path: str) -> bool:
    if any(method == one and of.fullmatch(path) for one, of in _WITHOUT_A_TOKEN):
        return True
    return (method, path) not in _WITH_A_TOKEN and _is_about_users(path)


def _is_about_users(path: str) -> bool:
    return any(path == one or path.startswith(f"{one}/") for one in _ABOUT_USERS)


def _refused(
    status: int, reason: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"detail": reason}, status, headers)

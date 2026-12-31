"""Answer under the own names alone, and know which of them stands behind TLS.

A page of another site can point its own name at this machine. So the server refuses
every name that is not its own.

The server speaks no TLS. A proxy does it for the public address and passes the name on
that the browser asked for. A request for this name counts as one over HTTPS. The origin
of the page, the cookie and the passkeys follow from that.
"""

from __future__ import annotations

from starlette.requests import HTTPConnection
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

_OWN = ("127.0.0.1", "localhost", "[::1]")


class OwnNames:
    """Refuses a request for another name, and puts the scheme right."""

    def __init__(self, app: ASGIApp, *, host: str, public_address: str | None) -> None:
        self._app = app
        scheme, _, name = (public_address or "").partition("://")
        # The one name with TLS. It counts with its port, since behind another port of
        # this name there is none.
        self._with_tls = name if scheme == "https" else None
        # An address to listen on is a name of the server only without a public one.
        self._names = {*_OWN} if public_address else {*_OWN, host.lower()}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            asked = HTTPConnection(scope).headers.get("host", "").lower()
            if asked == self._with_tls:
                scheme = "https" if scope["type"] == "http" else "wss"
                scope = {**scope, "scheme": scheme}
            elif _without_port(asked) not in self._names:
                refusal = PlainTextResponse("Invalid host header", 400)
                await refusal(scope, receive, send)
                return
        await self._app(scope, receive, send)


def _without_port(asked: str) -> str:
    name, colon, port = asked.rpartition(":")
    return name if colon and port.isascii() and port.isdigit() else asked

"""The headers that every answer of the server carries."""

from __future__ import annotations

from typing import Final

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# A browser keeps no answer. What it stored would stay there after the sign-out.
_HEADERS: Final = {
    "Cache-Control": "no-store",
    # An answer is what it says it is. It is no page, and no page shows it in a frame.
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    # Another site does not learn which address a link was on.
    "Referrer-Policy": "same-origin",
}


class OwnHeaders:
    """Adds the headers to each answer. A route that sets one itself keeps it."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        await self._app(scope, receive, with_headers)

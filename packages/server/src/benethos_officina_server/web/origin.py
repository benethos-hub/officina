"""Tell a page of this server from a page of another site.

A browser lets the page of any site send a request or open a WebSocket to
this machine. It names the site in ``Origin``. The server does not let such a
page change or follow anything.
"""

from __future__ import annotations

from fastapi import HTTPException, Request
from starlette.requests import HTTPConnection


def over_tls(connection: HTTPConnection) -> bool:
    """Say whether the browser asks over HTTPS."""
    return connection.url.scheme in ("https", "wss")


def own_origin(connection: HTTPConnection) -> str:
    """Return the origin of a page of this server at the address that is asked."""
    scheme = "https" if over_tls(connection) else "http"
    return f"{scheme}://{connection.headers.get('host')}"


def is_own_page(connection: HTTPConnection) -> bool:
    """Say whether the page that asks came from the address it asks.

    A client that is no browser names no origin.
    """
    origin = connection.headers.get("origin")
    return origin is None or origin == own_origin(connection)


def names_own_page(connection: HTTPConnection) -> bool:
    """Say whether the page that asks is one of this server and says so."""
    return "origin" in connection.headers and is_own_page(connection)


async def refuse_other_sites(request: Request) -> None:
    """Refuse a request that the page of another site sent."""
    if not is_own_page(request):
        raise HTTPException(403, "The page of another site cannot do this.")

"""Other browsers at the server of a test."""

from __future__ import annotations

from httpx import ASGITransport, AsyncClient


def another_browser(
    api: AsyncClient, page: str = "http://127.0.0.1", address: str | None = None
) -> AsyncClient:
    """Return a browser with a page of the server that ``api`` asks. It has no cookie.

    Its requests go to ``address``, which is that of the page when nobody names one.
    """
    transport = api._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(
        transport=transport, base_url=address or page, headers={"Origin": page}
    )

"""Other browsers at the server of a test."""

from __future__ import annotations

from typing import Final

from httpx import ASGITransport, AsyncClient

# What a user of a test chooses in place of the one-time password.
PASSWORD: Final = "a password of my own"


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


async def first_sign_in(
    browser: AsyncClient,
    name: str,
    one_time: str,
    headers: dict[str, str] | None = None,
) -> None:
    """Sign in with a one-time password and choose ``PASSWORD`` in its place."""
    body = {"name": name, "password": one_time}
    begun = await browser.post("/api/session", json=body, headers=headers)
    assert begun.json()["state"] == "password_due"
    new = {"new_password": PASSWORD}
    chosen = await browser.put("/api/me/password", json=new, headers=headers)
    assert chosen.json()["state"] == "signed_in"

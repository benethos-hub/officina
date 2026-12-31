"""The page of another site changes nothing, on whatever path it tries."""

from __future__ import annotations

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient

from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web.who_asks import SignIn

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
OTHER = {"Origin": "https://other.example"}
PASSWORD = "a password of my own"


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session")


async def _refuses_every_change(
    api: AsyncClient, headers: dict[str, str] | None = None
) -> None:
    app = api._transport.app  # type: ignore[attr-defined]
    asked = [
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods - {"GET", "HEAD", "OPTIONS"}
    ]
    assert ("POST", "/api/session") in asked
    for method, path in asked:
        url = path.replace("{", "").replace("}", "")
        answer = await api.request(method, url, headers=OTHER | (headers or {}))
        assert answer.status_code == 403, (method, path)
        said = {"detail": "The page of another site cannot do this."}
        assert answer.json() == said, (method, path)


async def test_the_page_of_another_site_changes_nothing(
    api: AsyncClient, entrance: Entrance
) -> None:
    made = await entrance.users.create_administrator("Ada")
    await _refuses_every_change(api)

    given = {"name": "Ada", "password": made.password}
    await api.post("/api/session", json=given, headers=OWN)
    await api.put("/api/me/password", json={"new_password": PASSWORD}, headers=OWN)
    new = {"name": "a trial", "days": 1, "proof": {"password": PASSWORD}}
    token = await api.post("/api/me/tokens", json=new, headers=OWN)
    await _refuses_every_change(api)
    # The session is still there.
    assert (await api.get("/api/me")).status_code == 200

    api.cookies.clear()
    program = {"Authorization": f"Bearer {token.json()['value']}"}
    await _refuses_every_change(api, program)

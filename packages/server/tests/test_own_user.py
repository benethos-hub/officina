"""Users keep what belongs to them, and see where they are signed in."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient

from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web.who_asks import SignIn

pytestmark = pytest.mark.nobody_signed_in
PASSWORD = "a password of my own"


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session", required=True)


async def _enter(api: AsyncClient, name: str, password: str, says: str) -> AsyncClient:
    """Another browser that signed in at the same server."""
    app = api._transport.app  # type: ignore[attr-defined]
    browser = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://127.0.0.1",
        headers={"Origin": "http://127.0.0.1", "User-Agent": says},
    )
    body = {"name": name, "password": password}
    assert (await browser.post("/api/session", json=body)).status_code == 200
    return browser


async def _new_user(api: AsyncClient, entrance: Entrance, name: str) -> AsyncClient:
    made = await entrance.users.create_administrator(name)
    browser = await _enter(api, name, made.password, "the first browser")
    await browser.put("/api/me/password", json={"new_password": PASSWORD})
    return browser


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> AsyncClient:
    return await _new_user(api, entrance, "Ada")


async def _sessions(browser: AsyncClient) -> list[dict[str, Any]]:
    return list((await browser.get("/api/me/sessions")).json()["sessions"])


async def test_a_text_for_the_own_agents_is_kept(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance
) -> None:
    found = (await ada.get("/api/me")).json()
    assert (found["name"], found["administrator"], found["text"]) == ("Ada", True, "")
    assert found["password_set_at"] is not None
    changed = await ada.patch("/api/me", json={"text": "Answer in short.\n"})
    assert changed.json() == found | {"text": "Answer in short.\n"}
    assert (await ada.get("/api/me")).json() == changed.json()
    bo = await _new_user(api, entrance, "Bo")
    assert (await bo.get("/api/me")).json()["text"] == ""


@pytest.mark.parametrize(
    "body",
    [{}, {"text": "x" * 10_001}, {"text": "a\0b"}, {"text": "", "administrator": True}],
)
async def test_nothing_but_a_text_that_fits_is_taken(
    ada: AsyncClient, body: dict[str, Any]
) -> None:
    assert (await ada.patch("/api/me", json=body)).status_code == 422
    assert (await ada.patch("/api/me", json={"text": "x" * 10_000})).status_code == 200


async def test_users_see_and_end_their_own_sessions(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance
) -> None:
    second = await _enter(api, "Ada", PASSWORD, "the second browser")
    third = await _enter(api, "Ada", PASSWORD, "the third browser")
    bo = await _new_user(api, entrance, "Bo")
    found = await _sessions(ada)
    own = [one["browser"] for one in found if one["own"]]
    assert (len(found), own) == (3, ["the first browser"])
    of_second = next(one for one in found if one["browser"] == "the second browser")
    path = f"/api/me/sessions/{of_second['id']}"
    # Nobody ends the session of another user.
    assert (await bo.delete(path)).status_code == 404
    assert (await second.get("/api/me")).status_code == 200
    assert (await ada.delete(path)).status_code == 204
    assert (await second.get("/api/me")).status_code == 401
    assert (await ada.delete(path)).status_code == 404
    assert (await ada.delete("/api/me/sessions")).status_code == 204
    assert (await third.get("/api/me")).status_code == 401
    assert [one["own"] for one in await _sessions(ada)] == [True]
    assert (await bo.get("/api/me")).status_code == 200


async def test_a_session_that_is_over_is_not_listed(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    await _enter(api, "Ada", PASSWORD, "the second browser")
    with psycopg.connect(tables) as connection:
        connection.execute(
            "UPDATE sessions SET used_at = used_at - interval '9 hours'"
            " WHERE browser = 'the second browser'"
        )
    assert [one["browser"] for one in await _sessions(ada)] == ["the first browser"]


async def test_users_read_their_own_part_of_the_record(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance
) -> None:
    bo = await _new_user(api, entrance, "Bo")
    await _enter(api, "Bo", PASSWORD, "the second browser")
    await bo.delete("/api/me/sessions")
    page = (await bo.get("/api/me/sign-ins", params={"most": 2})).json()
    assert [one["kind"] for one in page["entries"]] == ["sessions_ended", "signed_in"]
    assert (page["older"], page["total"]) == (True, 5)
    after = {"after": page["entries"][-1]["number"]}
    rest = (await bo.get("/api/me/sign-ins", params=after)).json()
    kinds = ["password_changed", "signed_in", "user_made"]
    assert [one["kind"] for one in rest["entries"]] == kinds
    assert {one["user"]["name"] for one in page["entries"] + rest["entries"]} == {"Bo"}

"""A program comes in with a token, and reaches no way in."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
import uvicorn
from httpx import ASGITransport, AsyncClient, Response
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from benethos_officina_server.domain.users import tokens as module
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web.who_asks import SignIn

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
PASSWORD = "a password of my own"


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session", looks_every=0.05)


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> AsyncClient:
    """The page of a user who signed in and chose a password."""
    made = await entrance.users.create_administrator("Ada")
    body = {"name": "Ada", "password": made.password}
    await api.post("/api/session", json=body, headers=OWN)
    await api.put("/api/me/password", json={"new_password": PASSWORD}, headers=OWN)
    return api


async def _make(api: AsyncClient, password: str = PASSWORD, **changed: Any) -> Response:
    body = {"name": "a trial", "days": 30, "proof": {"password": password}} | changed
    return await api.post("/api/me/tokens", json=body, headers=OWN)


def _program(api: AsyncClient, value: str) -> AsyncClient:
    """A program at the same server. It names no origin and holds no cookie."""
    app = api._transport.app  # type: ignore[attr-defined]
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://127.0.0.1",
        headers={"Authorization": f"Bearer {value}"},
    )


def _change(tables: str, sql: str) -> None:
    with psycopg.connect(tables) as connection:
        connection.execute(sql)  # type: ignore[call-overload]


async def test_a_token_is_shown_once_and_stored_as_a_hash(
    ada: AsyncClient, tables: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    answer = await _make(ada)
    assert answer.status_code == 201
    assert answer.headers["cache-control"] == "no-store"
    value, token = answer.json()["value"], answer.json()["token"]
    assert value.startswith("ofct_")
    assert len(value) == len("ofct_") + 43
    assert token["name"] == "a trial"
    ends = datetime.fromisoformat(token["ends"]) - datetime.now(UTC)
    assert timedelta(days=29, hours=23) < ends <= timedelta(days=30)
    listed = await ada.get("/api/me/tokens")
    assert listed.json() == {"tokens": [token]}
    assert value not in listed.text + caplog.text
    with psycopg.connect(tables) as connection:
        ((stored,),) = connection.execute("SELECT value_hash FROM tokens")
    assert stored == hashlib.sha256(value.encode()).digest()


async def test_a_program_does_what_its_user_may(ada: AsyncClient) -> None:
    value = (await _make(ada)).json()["value"]
    program = _program(ada, value)
    assert (await program.get("/api/session")).json()["user"]["name"] == "Ada"
    # It names no origin, since no browser adds a token by itself.
    started = await program.post("/api/chats", json={"text": "a text"})
    assert started.status_code == 201
    assert (await ada.get("/api/me/tokens")).json()["tokens"][0]["last_used"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/me/tokens"),
        ("POST", "/api/me/tokens"),
        ("PUT", "/api/me/password"),
        ("PATCH", "/api/me"),
        ("GET", "/api/me/sessions"),
        ("GET", "/api/users"),
        ("DELETE", "/api/users/one"),
        ("GET", "/api/sign-ins"),
    ],
)
async def test_a_token_reaches_no_way_in(
    ada: AsyncClient, method: str, path: str
) -> None:
    program = _program(ada, (await _make(ada)).json()["value"])
    # The cookie of a user beside it changes nothing.
    program.cookies.update(ada.cookies)
    answer = await program.request(method, path, json={}, headers=OWN)
    assert answer.status_code == 403
    assert answer.json()["detail"] == "A token does not reach this."


async def test_a_token_needs_the_password_again(ada: AsyncClient) -> None:
    assert (await _make(ada, "a wrong password")).status_code == 403
    for changed in (
        {"proof": None},
        {"days": 0},
        {"days": 366},
        {"name": " "},
        {"name": "a\u200bb"},
        {"name": "a" * 61},
    ):
        assert (await _make(ada, **changed)).status_code == 422
    assert (await ada.get("/api/me/tokens")).json() == {"tokens": []}


async def test_a_wrong_proof_counts_like_a_wrong_sign_in(ada: AsyncClient) -> None:
    for _ in range(10):
        assert (await _make(ada, "a wrong password")).status_code == 403
    waits = await _make(ada)
    assert waits.status_code == 429
    assert int(waits.headers["retry-after"]) > 60


async def test_a_token_that_does_not_count_is_refused(
    ada: AsyncClient, tables: str
) -> None:
    made = (await _make(ada)).json()
    program = _program(ada, made["value"])
    for change, back in (
        ("UPDATE tokens SET ends_at = now()", "UPDATE tokens SET ends_at = 'infinity'"),
        ("UPDATE users SET active = false", "UPDATE users SET active = true"),
    ):
        _change(tables, change)
        assert (await program.get("/api/runs")).status_code == 401
        _change(tables, back.replace("'infinity'", "now() + interval '1 day'"))
        assert (await program.get("/api/runs")).status_code == 200
    path = f"/api/me/tokens/{made['token']['id']}"
    assert (await ada.delete(path, headers=OWN)).status_code == 204
    assert (await program.get("/api/runs")).status_code == 401
    assert (await ada.delete(path, headers=OWN)).status_code == 404


async def test_a_token_that_ended_leaves_the_list_after_30_days(
    ada: AsyncClient, tables: str
) -> None:
    await _make(ada)

    async def names() -> list[str]:
        listed = (await ada.get("/api/me/tokens")).json()["tokens"]
        return [one["name"] for one in listed]

    named = await names()
    assert len(named) == 1
    _change(tables, "UPDATE tokens SET ends_at = now() - interval '29 days'")
    assert await names() == named
    _change(tables, "UPDATE tokens SET ends_at = now() - interval '31 days'")
    assert await names() == []


async def test_a_user_has_a_most_of_tokens(
    ada: AsyncClient, tables: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_MOST_OF_A_USER", 2)
    assert [(await _make(ada)).status_code for _ in range(2)] == [201, 201]
    refused = await _make(ada)
    assert refused.status_code == 409
    assert "at most 2 tokens" in refused.json()["detail"]
    # One that ended does not count, and is listed for a while.
    _change(tables, "UPDATE tokens SET ends_at = now() - interval '29 days'")
    assert (await _make(ada)).status_code == 201
    assert len((await ada.get("/api/me/tokens")).json()["tokens"]) == 3
    _change(tables, "UPDATE tokens SET ends_at = ends_at - interval '2 days'")
    assert (await _make(ada)).status_code == 201
    assert len((await ada.get("/api/me/tokens")).json()["tokens"]) == 2


async def test_nobody_removes_the_token_of_another_user(
    ada: AsyncClient, entrance: Entrance
) -> None:
    made = (await _make(ada)).json()
    bob = await entrance.users.create_administrator("Bob")
    other = _program(ada, "")
    del other.headers["Authorization"]
    body = {"name": "Bob", "password": bob.password}
    await other.post("/api/session", json=body, headers=OWN)
    await other.put("/api/me/password", json={"new_password": PASSWORD}, headers=OWN)
    assert (await other.get("/api/me/tokens")).json() == {"tokens": []}
    path = f"/api/me/tokens/{made['token']['id']}"
    assert (await other.delete(path, headers=OWN)).status_code == 404
    assert (await _program(ada, made["value"]).get("/api/runs")).status_code == 200


async def test_wrong_tokens_close_an_address_but_not_for_a_right_one(
    ada: AsyncClient,
) -> None:
    right = _program(ada, (await _make(ada)).json()["value"])
    value = "ofct_a-token-that-nobody-made"  # pragma: allowlist secret
    wrong = _program(ada, value)
    for _ in range(10):
        assert (await wrong.get("/api/runs")).status_code == 401
    for _ in range(3):
        closed = await wrong.get("/api/runs")
        assert closed.status_code == 429
        # It is not counted, so the wait does not begin anew.
        assert int(closed.headers["retry-after"]) <= 15 * 60
    assert (await right.get("/api/runs")).status_code == 200


async def test_wrong_tokens_do_not_close_the_sign_in(ada: AsyncClient) -> None:
    value = "ofct_a-token-that-nobody-made"  # pragma: allowlist secret
    wrong = _program(ada, value)
    for _ in range(11):
        answer = await wrong.get("/api/runs")
    assert answer.status_code == 429
    # A person at the same machine signs in and shows who it is, as before.
    body = {"name": "Ada", "password": PASSWORD}
    assert (await ada.post("/api/session", json=body, headers=OWN)).status_code == 200
    assert (await _make(ada)).status_code == 201


async def test_wrong_passwords_do_not_close_the_tokens(ada: AsyncClient) -> None:
    for number in range(10):
        body = {"name": f"nobody {number}", "password": "a wrong password"}
        answer = await ada.post("/api/session", json=body, headers=OWN)
        assert answer.status_code == 403
    assert (await _make(ada)).status_code == 429
    value = "ofct_a-token-that-nobody-made"  # pragma: allowlist secret
    assert (await _program(ada, value).get("/api/runs")).status_code == 401


async def test_only_a_header_with_a_bearer_carries_a_token(ada: AsyncClient) -> None:
    value = (await _make(ada)).json()["value"]
    program = _program(ada, value)
    for header, status in (
        (f"bearer {value}", 200),
        (f"Basic {value}", 401),
        (value, 401),
        ("Bearer", 401),
        ("Bearer ", 401),
    ):
        answer = await program.get("/api/runs", headers={"Authorization": header})
        assert answer.status_code == status, header
    del program.headers["Authorization"]
    assert (await program.get(f"/api/runs?token={value}")).status_code == 401


async def test_a_use_is_not_stored_with_each_request(
    ada: AsyncClient, tables: str
) -> None:
    program = _program(ada, (await _make(ada)).json()["value"])

    async def used() -> str:
        await program.get("/api/runs")
        found: str = (await ada.get("/api/me/tokens")).json()["tokens"][0]["last_used"]
        return found

    first = await used()
    await asyncio.sleep(0.01)
    assert await used() == first
    _change(tables, "UPDATE tokens SET used_at = now() - interval '1 minute'")
    assert await used() > first


@pytest.fixture
async def address(ada: AsyncClient) -> AsyncIterator[str]:
    """The same application behind a real port, for the live connections."""
    app = ada._transport.app  # type: ignore[attr-defined]
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_config=None))
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:
            await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"ws://127.0.0.1:{port}/api/live/changes"
    server.should_exit = True
    await serving


async def test_a_live_connection_ends_with_its_token(
    ada: AsyncClient, address: str
) -> None:
    made = (await _make(ada)).json()
    headers = {"Authorization": f"Bearer {made['value']}"}
    async with connect(address, additional_headers=headers) as connection:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.3):
                await connection.recv()
        path = f"/api/me/tokens/{made['token']['id']}"
        await ada.delete(path, headers=OWN)
        with pytest.raises(ConnectionClosed) as closed:
            async with asyncio.timeout(5):
                await connection.recv()
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4401

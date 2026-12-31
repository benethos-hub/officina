"""Who signs in gets a session, and nothing answers without one."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

import psycopg
import pytest
import uvicorn
from fastapi.routing import APIRoute, APIWebSocketRoute
from httpx import AsyncClient, Response
from starlette.requests import HTTPConnection
from starlette.routing import Route
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.proofs import Given, ProofRefusedError
from benethos_officina_server.domain.users.users import Users
from benethos_officina_server.web.who_asks import OPEN, SignIn, address_of

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
NEW = "a password of my own"
COOKIE = "officina_session"


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    """Every path asks for a user, and a live connection looks often."""
    return SignIn(entrance, COOKIE, looks_every=0.05)


@pytest.fixture
def users(entrance: Entrance) -> Users:
    return entrance.users


@pytest.fixture
async def one_time(users: Users) -> str:
    return (await users.create_administrator("Ada")).password


def _change(tables: str, sql: str) -> None:
    with psycopg.connect(tables) as connection:
        connection.execute(sql)  # type: ignore[call-overload]


async def _sign_in(api: AsyncClient, password: str, name: str = "Ada") -> Response:
    return await api.post(
        "/api/session", json={"name": name, "password": password}, headers=OWN
    )


async def _choose(api: AsyncClient, new: str = NEW, old: str | None = None) -> Response:
    body: dict[str, Any] = {"new_password": new}
    if old is not None:
        body["proof"] = {"password": old}
    return await api.put("/api/me/password", json=body, headers=OWN)


@pytest.fixture
async def ada(api: AsyncClient, one_time: str) -> AsyncClient:
    """The page of a user who signed in and chose a password."""
    assert (await _sign_in(api, one_time)).status_code == 200
    assert (await _choose(api)).status_code == 200
    return api


def _other(api: AsyncClient) -> AsyncClient:
    """Another browser at the same server."""
    return AsyncClient(transport=api._transport, base_url="http://127.0.0.1")


async def test_the_way_from_a_one_time_password_to_a_session(
    api: AsyncClient, users: Users, tables: str
) -> None:
    nobody = {"state": "nobody", "ways": [], "user": None}
    first = await api.get("/api/session")
    assert first.json() == nobody | {"users_exist": False}
    made = await users.create_administrator("Ada")
    assert (await api.get("/api/session")).json() == nobody | {"users_exist": True}

    answer = await _sign_in(api, made.password, " ada ")
    assert answer.status_code == 200
    assert answer.json()["state"] == "password_due"
    assert (await api.get("/api/runs")).status_code == 403

    chosen = await _choose(api)
    assert chosen.json() == (await api.get("/api/session")).json()
    assert chosen.json()["state"] == "signed_in"
    assert chosen.json()["user"]["name"] == "Ada"
    assert chosen.json()["user"]["administrator"] is True
    assert (await api.get("/api/runs")).json() == []

    assert (await api.delete("/api/session", headers=OWN)).status_code == 204
    assert (await api.get("/api/session")).json()["state"] == "nobody"
    assert (await api.get("/api/runs")).status_code == 401
    assert (await _sign_in(api, NEW)).json()["state"] == "signed_in"


async def test_a_one_time_password_holds_for_one_sign_in(
    api: AsyncClient, one_time: str
) -> None:
    assert (await _sign_in(api, one_time)).status_code == 200
    assert (await _sign_in(_other(api), one_time)).status_code == 403
    # The first one goes on with it.
    assert (await _choose(api, one_time)).status_code == 422
    assert (await _choose(api)).status_code == 200


async def test_every_refused_sign_in_gets_the_same_answer(
    api: AsyncClient, one_time: str, tables: str
) -> None:
    refused = [
        await _sign_in(api, "a wrong password"),
        await _sign_in(api, one_time, "Bob"),
        await _sign_in(api, "a wrong password", "Bob"),
    ]
    _change(tables, "UPDATE users SET one_time_until = now() - interval '1 second'")
    refused.append(await _sign_in(api, one_time))
    _change(tables, "UPDATE users SET one_time_until = NULL, active = false")
    refused.append(await _sign_in(api, one_time))
    assert {one.status_code for one in refused} == {403}
    assert len({one.text for one in refused}) == 1
    assert not any("set-cookie" in one.headers for one in refused)
    _change(tables, "UPDATE users SET active = true")
    assert (await _sign_in(api, one_time)).status_code == 200


async def test_a_name_that_cannot_be_stored_is_refused(api: AsyncClient) -> None:
    refused = await _sign_in(api, "a wrong password", "Ada\0")
    assert refused.status_code == 422
    assert "a wrong password" not in refused.text


@pytest.mark.parametrize(
    "path", ["/api/session", "/api/session/second-factor", "/api/chats"]
)
async def test_a_large_request_is_not_read_to_its_end(
    api: AsyncClient, one_time: str, path: str
) -> None:
    sent = 0

    async def many_spaces() -> AsyncIterator[bytes]:
        nonlocal sent
        for _ in range(100):
            sent += 1
            yield b" " * 100_000

    if path == "/api/chats":
        refused = await api.post(path, content=many_spaces(), headers=OWN)
        assert (refused.status_code, sent) == (401, 0)
        await _sign_in(api, one_time)
        await _choose(api)
    refused = await api.post(path, content=many_spaces(), headers=OWN)
    assert refused.status_code == 413
    assert sent <= 21


async def test_who_guesses_has_to_wait(api: AsyncClient, one_time: str) -> None:
    for _ in range(10):
        assert (await _sign_in(api, "a wrong password")).status_code == 403
    waits = await _sign_in(api, one_time)
    assert waits.status_code == 429
    assert 60 < int(waits.headers["retry-after"]) <= 15 * 60


async def test_many_tries_at_once_are_not_all_let_through(
    api: AsyncClient, one_time: str
) -> None:
    answers = await asyncio.gather(
        *(_sign_in(_other(api), "a wrong password") for _ in range(30))
    )
    assert [one.status_code for one in answers].count(403) == 10


def test_an_address_that_a_proxy_names_is_cut() -> None:
    scope = {"type": "http", "headers": [], "client": ("x" * 5_000, 0)}
    assert address_of(HTTPConnection(scope)) == "x" * 64


async def test_no_path_answers_without_a_user(api: AsyncClient, one_time: str) -> None:
    app = api._transport.app  # type: ignore[attr-defined]
    asked = 0
    for route in app.routes:
        if isinstance(route, APIWebSocketRoute):
            continue
        assert isinstance(route, APIRoute | Route)
        path = route.path.replace("{", "").replace("}", "")
        for method in route.methods or ():
            answer = await api.request(method, path, headers=OWN)
            # This path is open and answers 401 by itself when no sign-in waits.
            let_through = answer.status_code != 401 or "is over" in answer.text
            assert let_through is ((method, path) in OPEN), (method, path)
            asked += 1
    assert asked > 60
    for path in ("/", "/api/session/", "/api/session/x", "/api//session", "/api/no"):
        assert (await api.get(path)).status_code == 401
    # The same holds for one who only came with a one-time password.
    await _sign_in(api, one_time)
    for path in ("/api/runs", "/api/openapi.json", "/api/no"):
        assert (await api.get(path)).status_code == 403


async def test_the_cookie_is_for_the_server_alone(
    api: AsyncClient, one_time: str, tables: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    answer = await _sign_in(api, one_time)
    secret = answer.cookies[COOKIE]
    said = answer.headers["set-cookie"].lower()
    assert "httponly" in said and "samesite=strict" in said and "path=/api" in said
    assert len(secret) >= 43
    assert secret not in answer.text
    with psycopg.connect(tables) as connection:
        ((stored,),) = connection.execute("SELECT secret_hash FROM sessions")
    assert stored == hashlib.sha256(secret.encode()).digest()
    assert secret not in caplog.text
    assert one_time not in caplog.text


async def test_a_wrong_field_is_refused_without_its_content(
    ada: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    for body in (
        {"new_password": "too short"},
        {"new_password": "far too long" * 30},
        {"new_password": NEW + "2", "proof": {"password": "a secret", "more": 1}},
    ):
        answer = await ada.put("/api/me/password", json=body, headers=OWN)
        assert answer.status_code == 422
        for text in ("too short", "far too", "a secret", NEW):
            assert text not in answer.text + caplog.text


async def test_a_request_with_a_session_has_to_name_its_origin(
    ada: AsyncClient,
) -> None:
    body = {"text": "a text"}
    for headers in ({}, {"Origin": "https://other.example"}, {"Origin": "null"}):
        assert (
            await ada.post("/api/chats", json=body, headers=headers)
        ).status_code == 403
    assert (await ada.post("/api/chats", json=body, headers=OWN)).status_code == 201


@pytest.mark.parametrize(
    ("change", "counts"),
    [
        ("used_at = now() - interval '7 hours 59 minutes'", True),
        ("used_at = now() - interval '8 hours'", False),
        ("begun_at = now() - interval '23 hours 59 minutes'", True),
        ("begun_at = now() - interval '24 hours'", False),
    ],
)
async def test_a_session_ends_by_time(
    ada: AsyncClient, tables: str, change: str, counts: bool
) -> None:
    _change(tables, f"UPDATE sessions SET {change}")
    assert (await ada.get("/api/runs")).status_code == (200 if counts else 401)


async def test_only_what_a_person_does_keeps_a_session_going(
    ada: AsyncClient, tables: str
) -> None:
    old = "used_at = now() - interval '7 hours'"
    young = "SELECT used_at > now() - interval '1 minute' FROM sessions"

    def is_young() -> bool:
        with psycopg.connect(tables) as connection:
            row = connection.execute(young).fetchone()  # type: ignore[call-overload]
        assert row is not None
        return bool(row[0])

    _change(tables, f"UPDATE sessions SET {old}")
    await ada.get("/api/runs", headers={"Officina-Follows": "1"})
    assert not is_young()
    await ada.get("/api/runs")
    assert is_young()


async def test_a_user_who_is_switched_off_is_out_at_once(
    ada: AsyncClient, tables: str
) -> None:
    _change(tables, "UPDATE users SET active = false")
    assert (await ada.get("/api/runs")).status_code == 401


async def test_a_new_password_ends_the_other_sessions(ada: AsyncClient) -> None:
    other = _other(ada)
    assert (await _sign_in(other, NEW)).status_code == 200
    before = ada.cookies[COOKIE]
    second = "another one of my own"
    assert (await _choose(ada, second)).status_code == 403
    assert (await _choose(ada, second, "a wrong password")).status_code == 403
    assert (await _choose(ada, NEW, NEW)).status_code == 422
    assert (await other.get("/api/runs")).status_code == 200
    assert (await _choose(ada, second, NEW)).status_code == 200
    assert (await other.get("/api/runs")).status_code == 401
    assert ada.cookies[COOKIE] != before
    assert (await ada.get("/api/runs")).status_code == 200
    assert (await _sign_in(other, NEW)).status_code == 403
    assert (await _sign_in(other, second)).status_code == 200


async def test_a_password_is_not_the_name(api: AsyncClient, users: Users) -> None:
    made = await users.create_administrator("Ada of the first yard")
    await _sign_in(api, made.password, made.name)
    answer = await _choose(api, "ADA of the first yard")
    assert answer.status_code == 422
    assert answer.json()["detail"] == "The password is the name of the user."


async def test_a_password_from_the_command_ends_the_sessions(
    ada: AsyncClient, users: Users
) -> None:
    given = await users.give_one_time_password("Ada")
    assert (await ada.get("/api/runs")).status_code == 401
    assert (await _sign_in(ada, NEW)).status_code == 403
    assert (await _sign_in(ada, given.password)).json()["state"] == "password_due"


async def test_a_session_that_ended_meanwhile_changes_no_password(
    ada: AsyncClient, entrance: Entrance, users: Users
) -> None:
    sessions = entrance.sessions
    signed_in = await sessions.find(ada.cookies[COOKIE], used=False)
    assert signed_in is not None
    changing = sessions.change_password(
        signed_in, Given("one", NEW), "a later password", ""
    )
    given = await users.give_one_time_password("Ada")
    with pytest.raises(ProofRefusedError):
        await changing
    due = replace(signed_in, password_due=True)
    with pytest.raises(ProofRefusedError):
        await sessions.change_password(due, Given("one"), "a later password", "")
    assert (await _sign_in(ada, given.password)).status_code == 200


async def test_sessions_that_are_over_are_removed(
    ada: AsyncClient, users: Users, tables: str
) -> None:
    made = await users.create_administrator("Bob")
    _change(tables, "UPDATE sessions SET used_at = now() - interval '9 hours'")
    await _sign_in(_other(ada), made.password, "Bob")
    with psycopg.connect(tables) as connection:
        assert connection.execute("SELECT count(*) FROM sessions").fetchone() == (1,)


async def test_a_user_has_at_most_ten_sessions(ada: AsyncClient, tables: str) -> None:
    _change(tables, "UPDATE sessions SET used_at = now() - interval '1 minute'")
    others = [_other(ada) for _ in range(10)]
    for one in others[:9]:
        await _sign_in(one, NEW)
    assert (
        await ada.get("/api/runs", headers={"Officina-Follows": "1"})
    ).status_code == 200
    await _sign_in(others[9], NEW)
    assert (await ada.get("/api/runs")).status_code == 401
    for one in others:
        assert (await one.get("/api/runs")).status_code == 200


async def test_a_second_sign_in_of_a_browser_ends_the_first(
    ada: AsyncClient, tables: str
) -> None:
    await _sign_in(ada, NEW)
    with psycopg.connect(tables) as connection:
        assert connection.execute("SELECT count(*) FROM sessions").fetchone() == (1,)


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


async def _code(address: str, headers: dict[str, str]) -> int | None:
    async with asyncio.timeout(5):
        async with connect(address, additional_headers=headers) as connection:
            with pytest.raises(ConnectionClosed) as closed:
                await connection.recv()
    assert closed.value.rcvd is not None
    return closed.value.rcvd.code


async def test_a_live_connection_ends_with_its_session(
    ada: AsyncClient, address: str
) -> None:
    cookie = {"Cookie": f"{COOKIE}={ada.cookies[COOKIE]}"}
    async with connect(address, additional_headers=cookie) as connection:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.3):
                await connection.recv()
        await ada.delete("/api/session", headers=OWN)
        with pytest.raises(ConnectionClosed) as closed:
            async with asyncio.timeout(5):
                await connection.recv()
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4401
    assert await _code(address, cookie) == 4401


@pytest.mark.parametrize("failures", [1, 100])
async def test_a_failed_look_at_the_session_is_repeated(
    failures: int,
    ada: AsyncClient,
    address: str,
    entrance: Entrance,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    cookie = {"Cookie": f"{COOKIE}={ada.cookies[COOKIE]}"}
    find, looks = entrance.sessions.find, 0

    async def fails(secret: str, *, used: bool) -> Any:
        nonlocal looks
        looks += 1
        # The first look lets the connection in.
        if 1 < looks <= 1 + failures:
            raise ConnectionError("the database is away")
        return await find(secret, used=used)

    monkeypatch.setattr(entrance.sessions, "find", fails)
    async with connect(address, additional_headers=cookie) as connection:
        if failures == 1:
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.5):
                    await connection.recv()
            monkeypatch.setattr(entrance.sessions, "find", find)
            await ada.delete("/api/session", headers=OWN)
        with pytest.raises(ConnectionClosed) as closed:
            async with asyncio.timeout(5):
                await connection.recv()
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4401
    failed = [one for one in caplog.messages if "look at a session failed" in one]
    assert len(failed) == min(failures, 5)
    assert not any("database is away" in one for one in caplog.messages)


async def test_a_live_connection_needs_a_session_and_the_own_page(
    ada: AsyncClient, address: str
) -> None:
    assert await _code(address, {}) == 4401
    headers = {
        "Cookie": f"{COOKIE}={ada.cookies[COOKIE]}",
        "Origin": "https://other.example",
    }
    with pytest.raises(InvalidStatus):
        async with connect(address, additional_headers=headers):
            pass


async def test_a_live_connection_waits_for_a_password_of_the_own_choice(
    ada: AsyncClient, address: str, users: Users
) -> None:
    given = await users.give_one_time_password("Ada")
    await _sign_in(ada, given.password)
    cookie = {"Cookie": f"{COOKIE}={ada.cookies[COOKIE]}"}
    assert await _code(address, cookie) == 4401

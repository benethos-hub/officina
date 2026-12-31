"""The record says what happened to the users, and holds no secret."""

from __future__ import annotations

import asyncio
from typing import Any

import psycopg
import pytest
from httpx import AsyncClient

from benethos_officina_server.domain.users import record as module
from benethos_officina_server.domain.users import sessions
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web.who_asks import SignIn

pytestmark = pytest.mark.nobody_signed_in
PASSWORD = "a password of my own"
PROOF = {"password": PASSWORD}


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session")


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> AsyncClient:
    """The browser of an administrator."""
    made = await entrance.users.create_administrator("Ada")
    api.headers["Origin"] = "http://127.0.0.1"
    await _enter(api, "Ada", made.password)
    await api.put("/api/me/password", json={"new_password": PASSWORD})
    return api


async def _enter(api: AsyncClient, name: str, password: str) -> int:
    body = {"name": name, "password": password}
    return (await api.post("/api/session", json=body)).status_code


async def _refused(
    ada: AsyncClient, entrance: Entrance, name: str, password: str = "a wrong password"
) -> None:
    """Sign in in vain, and wait until the record has it."""
    assert await _enter(ada, name, password) == 403
    await asyncio.gather(*entrance.sessions._noting)


async def _record(ada: AsyncClient, **asked: Any) -> dict[str, Any]:
    answer = await ada.get("/api/sign-ins", params=asked)
    assert answer.status_code == 200
    return dict(answer.json())


def _kinds(page: dict[str, Any]) -> list[str]:
    return [one["kind"] for one in page["entries"]]


async def test_the_record_tells_what_happened_to_a_user(ada: AsyncClient) -> None:
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    token = (await ada.post("/api/me/tokens", json=new)).json()
    await ada.delete(f"/api/me/tokens/{token['token']['id']}")
    page = await _record(ada)
    assert _kinds(page) == [
        "token_removed",
        "token_made",
        "password_changed",
        "signed_in",
        "user_made",
    ]
    assert (page["total"], page["older"]) == (5, False)
    made, begun = page["entries"][1], page["entries"][-1]
    assert made["user"]["name"] == "Ada"
    assert (made["about"], made["by"], made["address"]) == (
        "a trial",
        None,
        "127.0.0.1",
    )
    # A command made the first user.
    assert (begun["address"], begun["by"]) == ("the machine of the server", None)
    assert token["value"] not in str(page)


async def test_the_record_names_who_did_it(ada: AsyncClient) -> None:
    new = {"name": "Bo", "proof": PROOF}
    made = (await ada.post("/api/users", json=new)).json()
    path = f"/api/users/{made['user']['id']}"
    given = await ada.post(f"{path}/password", json={"proof": PROOF})
    for body in (
        {"name": "Bob", "proof": PROOF},
        {"administrator": True, "proof": PROOF},
        {"administrator": False, "proof": PROOF},
        {"switched_off": True},
        {"switched_off": False, "proof": PROOF},
    ):
        assert (await ada.patch(path, json=body)).status_code == 200
        # What is so already is no change.
        if "name" not in body:
            assert (await ada.patch(path, json=body)).status_code == 200
    for what in ("/sessions", "/tokens", ""):
        body = {} if what else {"json": {"proof": PROOF}}
        done = await ada.request("DELETE", path + what, **body)
        assert done.status_code == 204
    page = await _record(ada, user=made["user"]["id"])
    assert _kinds(page) == [
        "user_removed",
        "tokens_ended",
        "sessions_ended",
        "switched_on",
        "switched_off",
        "mark_taken",
        "made_administrator",
        "renamed",
        "one_time_password_given",
        "user_made",
    ]
    for entry in page["entries"]:
        assert entry["by"]["name"] == "Ada"
        # The name went with the user.
        assert entry["user"] == {"id": made["user"]["id"], "name": None}
    for secret in (made["password"], given.json()["password"], PASSWORD, "Bob"):
        assert secret not in str(page)


async def test_a_wrong_password_is_in_the_record(
    ada: AsyncClient, entrance: Entrance
) -> None:
    await _refused(ada, entrance, "ADA")
    await _refused(ada, entrance, "typed in the wrong field", PASSWORD)
    wrong = {"name": "a trial", "days": 1, "proof": {"password": "another wrong one"}}
    assert (await ada.post("/api/me/tokens", json=wrong)).status_code == 403
    page = await _record(ada, most=3)
    assert _kinds(page) == ["refused"] * 3
    names = [one["user"] and one["user"]["name"] for one in page["entries"]]
    assert names == ["Ada", None, "Ada"]
    # What was typed there can be a password.
    assert "wrong" not in str(page)


async def test_a_refusal_does_not_wait_for_the_record(
    ada: AsyncClient,
    entrance: Entrance,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The record takes longer for a name that a user has. The answer shows no time."""
    go_on = asyncio.Event()

    async def slowly(*_: object) -> None:
        await go_on.wait()
        raise ValueError("Ada typed something")

    monkeypatch.setattr(sessions, "note_refused", slowly)
    async with asyncio.timeout(10):
        assert await _enter(ada, "Ada", "a wrong password") == 403
    (noting,) = entrance.sessions._noting
    assert not noting.done()
    go_on.set()
    await asyncio.wait([noting])
    # The name of the error alone is told, since its text can hold what was typed.
    assert "is not in the record: ValueError" in caplog.text
    assert "typed something" not in caplog.text
    assert not entrance.sessions._noting


async def test_the_end_of_the_server_waits_for_the_record_and_not_for_ever(
    ada: AsyncClient,
    entrance: Entrance,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    go_on = asyncio.Event()

    async def slowly(*_: object) -> None:
        await go_on.wait()

    monkeypatch.setattr(sessions, "note_refused", slowly)
    assert await _enter(ada, "Ada", "a wrong password") == 403
    (noting,) = entrance.sessions._noting
    try:
        async with asyncio.timeout(10):
            await entrance.sessions.finish_record(0.01)
            await asyncio.wait([noting])
    finally:
        go_on.set()
    assert noting.cancelled()
    assert "Refused sign-ins that are not in the record: 1" in caplog.text


async def test_an_attack_does_not_fill_the_record(
    ada: AsyncClient,
    entrance: Entrance,
    monkeypatch: pytest.MonkeyPatch,
    tables: str,
) -> None:
    monkeypatch.setattr(module, "_MOST_REFUSED", 2)
    for name in ("Ada", "nobody"):
        for _ in range(3):
            await _refused(ada, entrance, name)
    page = await _record(ada)
    names = [
        one["user"] and one["user"]["name"]
        for one in page["entries"]
        if one["kind"] == "refused"
    ]
    assert names == [None, None, "Ada", "Ada"]
    # An hour later it goes on.
    with psycopg.connect(tables) as connection:
        connection.execute("UPDATE sign_ins SET time = time - interval '61 minutes'")
    await _refused(ada, entrance, "Ada")
    assert _kinds(await _record(ada, most=1)) == ["refused"]
    assert (await _record(ada))["total"] == page["total"] + 1


async def test_the_record_comes_in_parts(ada: AsyncClient) -> None:
    first = await _record(ada, most=2)
    assert (len(first["entries"]), first["older"], first["total"]) == (2, True, 3)
    rest = await _record(ada, most=2, after=first["entries"][-1]["number"])
    assert (_kinds(rest), rest["older"]) == (["user_made"], False)
    for most in (0, 501):
        answer = await ada.get("/api/sign-ins", params={"most": most})
        assert answer.status_code == 422


async def test_an_entry_goes_after_90_days(ada: AsyncClient, tables: str) -> None:
    with psycopg.connect(tables) as connection:
        connection.execute(
            "UPDATE sign_ins SET time = time - interval '91 days'"
            " WHERE kind = 'user_made'"
        )
    page = await _record(ada)
    assert (_kinds(page), page["total"]) == (["password_changed", "signed_in"], 2)
    # The next entry removes it from the database.
    await _enter(ada, "Ada", PASSWORD)
    with psycopg.connect(tables) as connection:
        kinds = connection.execute("SELECT kind FROM sign_ins").fetchall()
    assert ("user_made",) not in kinds
    assert len(kinds) == 3

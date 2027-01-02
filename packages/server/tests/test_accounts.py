"""An administrator manages the users, and nobody locks out the last one."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.proofs import Given
from benethos_officina_server.shared.users import User
from given_browsers import PASSWORD, another_browser, first_sign_in

pytestmark = pytest.mark.nobody_signed_in
PROOF = {"password": PASSWORD}


async def _enter(browser: AsyncClient, name: str, password: str) -> Response:
    return await browser.post("/api/session", json={"name": name, "password": password})


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> AsyncClient:
    """The browser of an administrator."""
    made = await entrance.users.create_administrator("Ada")
    browser = another_browser(api)
    await first_sign_in(browser, "Ada", made.password)
    return browser


async def _make(ada: AsyncClient, name: str = "Bo", **changed: Any) -> Response:
    return await ada.post("/api/users", json={"name": name, "proof": PROOF} | changed)


@pytest.fixture
async def bo(ada: AsyncClient, api: AsyncClient) -> AsyncClient:
    """The browser of a user who is no administrator."""
    made = (await _make(ada)).json()
    browser = another_browser(api)
    await first_sign_in(browser, "Bo", made["password"])
    return browser


async def _account(ada: AsyncClient, name: str = "Bo") -> dict[str, Any]:
    users = (await ada.get("/api/users")).json()["users"]
    return next(one for one in users if one["name"] == name)


async def _state(browser: AsyncClient) -> str:
    return str((await browser.get("/api/session")).json()["state"])


async def test_an_administrator_makes_a_user(
    ada: AsyncClient, api: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    answer = await _make(ada, " Bo ")
    assert answer.status_code == 201
    assert answer.headers["cache-control"] == "no-store"
    made = answer.json()
    user = made["user"]
    assert (user["name"], user["role"]) == ("Bo", "user")
    assert user["state"] == "password_due"
    assert user["one_time_until"] == made["until"]
    holds = datetime.fromisoformat(made["until"]) - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < holds <= timedelta(days=7)
    # No later answer and no log line holds the password.
    listed = await ada.get("/api/users")
    assert made["password"] not in listed.text + caplog.text
    assert [one["name"] for one in listed.json()["users"]] == ["Ada", "Bo"]
    await first_sign_in(another_browser(api), "Bo", made["password"])


async def test_the_list_says_what_belongs_to_a_user(
    ada: AsyncClient, bo: AsyncClient, api: AsyncClient
) -> None:
    await _enter(another_browser(api), "Bo", PASSWORD)
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    assert (await bo.post("/api/me/tokens", json=new)).status_code == 201
    found = await _account(ada)
    assert (found["state"], found["sessions"]) == ("active", 2)
    assert (found["tokens"], found["second_factors"]) == (["a trial"], [])
    assert found["one_time_until"] is None
    assert found["password_set_at"] is not None
    assert found["last_sign_in"] is not None


async def test_every_user_reads_the_names_of_the_active_ones_and_no_more(
    ada: AsyncClient, bo: AsyncClient, api: AsyncClient
) -> None:
    for name in ("Di", "Cy"):
        assert (await _make(ada, name)).status_code == 201
    gone = await _account(ada, "Cy")
    path = f"/api/users/{gone['id']}"
    assert (await ada.patch(path, json={"switched_off": True})).is_success
    # Di has a one-time password and did not come yet. That makes no difference.
    names = ("Ada", "Bo", "Di")
    active = [{"id": (await _account(ada, one))["id"], "name": one} for one in names]
    for browser in (ada, bo):
        answer = await browser.get("/api/users/active")
        assert answer.json() == {"users": active}
    assert (await api.get("/api/users/active")).status_code == 401
    program = await _with_a_token(bo, api)
    refused = await program.get("/api/users/active")
    assert refused.json() == {"detail": "A token does not reach this."}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/users", None),
        ("POST", "/api/users", {"name": "Cy", "proof": PROOF}),
        ("PATCH", "/api/users/{id}", {"name": "Cy", "proof": PROOF}),
        ("POST", "/api/users/{id}/password", {"proof": PROOF}),
        ("DELETE", "/api/users/{id}/sessions", None),
        ("DELETE", "/api/users/{id}/tokens", None),
        ("DELETE", "/api/users/{id}", {"proof": PROOF}),
        ("GET", "/api/sign-ins", None),
    ],
)
async def test_a_user_without_the_mark_manages_nobody(
    ada: AsyncClient,
    bo: AsyncClient,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    path = path.replace("{id}", (await _account(ada, "Ada"))["id"])
    answer = await bo.request(method, path, json=body)
    assert answer.status_code == 403
    assert answer.json() == {"detail": "Only an administrator does this."}
    assert await _state(ada) == "signed_in"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PATCH", "", {"role": "user", "proof": PROOF}),
        ("PATCH", "", {"switched_off": True}),
        ("POST", "/password", {"proof": PROOF}),
        ("DELETE", "/sessions", None),
        ("DELETE", "/tokens", None),
        ("DELETE", "", {"proof": PROOF}),
    ],
)
async def test_nobody_does_it_to_the_own_user(
    ada: AsyncClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    own, unknown = (await _account(ada, "Ada"))["id"], uuid4()
    answer = await ada.request(method, f"/api/users/{own}{path}", json=body)
    assert answer.status_code == 409
    answer = await ada.request(method, f"/api/users/{unknown}{path}", json=body)
    assert answer.status_code == 404
    found = await _account(ada, "Ada")
    assert (found["role"], found["state"]) == ("administrator", "active")


async def test_a_wrong_password_makes_no_way_in(
    ada: AsyncClient, bo: AsyncClient
) -> None:
    path = f"/api/users/{(await _account(ada))['id']}"
    before = await _account(ada)
    wrong = {"proof": {"password": "a wrong password"}}
    for answer in (
        await _make(ada, "Cy", **wrong),
        await ada.patch(path, json={"role": "administrator"} | wrong),
        await ada.patch(path, json={"name": "Cy"} | wrong),
        await ada.patch(path, json={"switched_off": False} | wrong),
        await ada.post(f"{path}/password", json=wrong),
        await ada.request("DELETE", path, json=wrong),
    ):
        assert answer.status_code == 403
        assert answer.json() == {"detail": "The password is wrong."}
    # Without any proof nothing is even looked at.
    for answer in (
        await ada.post("/api/users", json={"name": "Cy"}),
        await ada.patch(path, json={"role": "administrator"}),
        await ada.post(f"{path}/password", json={}),
        await ada.delete(path),
    ):
        assert answer.status_code == 422
    assert await _account(ada) == before
    assert len((await ada.get("/api/users")).json()["users"]) == 2


async def test_a_name_belongs_to_one_user(ada: AsyncClient, bo: AsyncClient) -> None:
    assert (await _make(ada, "BO")).status_code == 409
    assert (await _make(ada, "a\nb")).status_code == 422
    path = f"/api/users/{(await _account(ada))['id']}"
    assert (
        await ada.patch(path, json={"name": "ada", "proof": PROOF})
    ).status_code == 409
    renamed = await ada.patch(path, json={"name": "BO", "proof": PROOF})
    assert (renamed.status_code, renamed.json()["name"]) == (200, "BO")
    # The session goes on, and the own user takes another name too.
    assert (await bo.get("/api/session")).json()["user"]["name"] == "BO"
    own = f"/api/users/{(await _account(ada, 'Ada'))['id']}"
    assert (
        await ada.patch(own, json={"name": "Ada L", "proof": PROOF})
    ).status_code == 200
    assert (await ada.get("/api/session")).json()["user"]["name"] == "Ada L"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "Cy", "switched_off": True},
        {"name": "Cy"},
        {"switched_off": False},
        {"switched_off": True, "proof": PROOF},
        {"state": "active"},
    ],
)
async def test_a_request_changes_one_thing(
    ada: AsyncClient, bo: AsyncClient, body: dict[str, Any]
) -> None:
    path = f"/api/users/{(await _account(ada))['id']}"
    answer = await ada.patch(path, json=body)
    assert answer.status_code == 422
    assert PASSWORD not in answer.text


async def test_the_role_counts_at_once(ada: AsyncClient, bo: AsyncClient) -> None:
    path = f"/api/users/{(await _account(ada))['id']}"
    for role, status in (("administrator", 200), ("user", 403)):
        body = {"role": role, "proof": PROOF}
        changed = await ada.patch(path, json=body)
        assert changed.json()["role"] == role
        assert (await bo.get("/api/users")).status_code == status


async def _with_a_token(browser: AsyncClient, api: AsyncClient) -> AsyncClient:
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    value = (await browser.post("/api/me/tokens", json=new)).json()["value"]
    program = another_browser(api)
    program.headers["Authorization"] = f"Bearer {value}"
    assert (await program.get("/api/projects")).status_code == 200
    return program


async def test_a_user_who_is_switched_off_is_out(
    ada: AsyncClient, bo: AsyncClient, api: AsyncClient
) -> None:
    program = await _with_a_token(bo, api)
    path = f"/api/users/{(await _account(ada))['id']}"
    off = await ada.patch(path, json={"switched_off": True})
    assert (off.json()["state"], off.json()["sessions"]) == ("switched_off", 0)
    assert await _state(bo) == "nobody"
    assert (await program.get("/api/projects")).status_code == 401
    assert (await _enter(bo, "Bo", PASSWORD)).status_code == 403
    given = await ada.post(f"{path}/password", json={"proof": PROOF})
    assert given.status_code == 409
    # Switched on again, the user signs in anew. Nothing of before comes back.
    on = await ada.patch(path, json={"switched_off": False, "proof": PROOF})
    assert (on.json()["state"], on.json()["tokens"]) == ("active", [])
    assert await _state(bo) == "nobody"
    assert (await program.get("/api/projects")).status_code == 401
    assert (await _enter(bo, "Bo", PASSWORD)).status_code == 200


async def test_a_one_time_password_ends_the_sessions_and_the_tokens(
    ada: AsyncClient, bo: AsyncClient, api: AsyncClient
) -> None:
    program = await _with_a_token(bo, api)
    path = f"/api/users/{(await _account(ada))['id']}/password"
    given = await ada.post(path, json={"proof": PROOF})
    assert given.status_code == 200
    assert given.headers["cache-control"] == "no-store"
    assert await _state(bo) == "nobody"
    found = await _account(ada)
    assert (found["state"], found["password_set_at"]) == ("password_due", None)
    assert found["tokens"] == []
    assert (await program.get("/api/projects")).status_code == 401
    assert (await _enter(bo, "Bo", PASSWORD)).status_code == 403
    new = {"new_password": "another one of my own"}
    await _enter(bo, "Bo", given.json()["password"])
    assert (await bo.put("/api/me/password", json=new)).status_code == 200


async def test_the_own_new_password_leaves_the_tokens(
    bo: AsyncClient, api: AsyncClient, entrance: Entrance
) -> None:
    program = await _with_a_token(bo, api)
    new = {"new_password": "another one of my own", "proof": PROOF}
    assert (await bo.put("/api/me/password", json=new)).status_code == 200
    assert (await program.get("/api/projects")).status_code == 200
    # The command at the server is a way back in. So it ends them.
    await entrance.users.give_one_time_password("Bo")
    assert (await program.get("/api/projects")).status_code == 401


async def test_a_user_who_is_removed_is_gone(
    ada: AsyncClient, bo: AsyncClient, api: AsyncClient
) -> None:
    program = await _with_a_token(bo, api)
    path = f"/api/users/{(await _account(ada))['id']}"
    body = {"proof": PROOF}
    assert (await ada.request("DELETE", path, json=body)).status_code == 204
    assert await _state(bo) == "nobody"
    assert (await program.get("/api/projects")).status_code == 401
    assert (await _enter(bo, "Bo", PASSWORD)).status_code == 403
    assert (await ada.request("DELETE", path, json=body)).status_code == 404
    # The name is free again.
    assert (await _make(ada)).status_code == 201


async def test_an_administrator_ends_the_sessions_and_the_tokens(
    ada: AsyncClient, bo: AsyncClient, api: AsyncClient
) -> None:
    program = await _with_a_token(bo, api)
    path = f"/api/users/{(await _account(ada))['id']}"
    assert (await ada.delete(f"{path}/sessions")).status_code == 204
    assert await _state(bo) == "nobody"
    assert (await program.get("/api/projects")).status_code == 200
    assert (await ada.delete(f"{path}/tokens")).status_code == 204
    assert (await program.get("/api/projects")).status_code == 401
    assert (await _enter(bo, "Bo", PASSWORD)).status_code == 200


async def test_one_administrator_is_left_when_two_change_each_other(
    ada: AsyncClient, entrance: Entrance, database: Database
) -> None:
    await _make(ada, role="administrator")
    async with database.transaction() as data:
        users = await data.users.all()
    first, second = users
    given = Given("127.0.0.1")
    done = await asyncio.gather(
        entrance.accounts.switch(first, given, second.id, off=True),
        entrance.accounts.switch(second, given, first.id, off=True),
        return_exceptions=True,
    )
    assert [type(one) for one in done].count(NotAllowedError) == 1
    async with database.transaction() as data:
        assert len(await data.users.lock_administrators()) == 1


async def test_a_token_is_not_made_for_somebody_who_was_switched_off_meanwhile(
    ada: AsyncClient, bo: AsyncClient, entrance: Entrance, database: Database
) -> None:
    async with database.transaction() as data:
        by, user = await data.users.all()
    path = f"/api/users/{user.id}"
    checked = entrance.tokens._proofs.check

    async def check_slowly(who: User, given: Given) -> str:
        stored = await checked(who, given)
        await ada.patch(path, json={"switched_off": True})
        return stored

    entrance.tokens._proofs.check = check_slowly  # type: ignore[method-assign]
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    assert (await bo.post("/api/me/tokens", json=new)).status_code == 403
    assert (await entrance.tokens.of_user(user.id)) == []
    assert by.name == "Ada"


async def test_a_token_is_not_made_when_the_password_changed_meanwhile(
    bo: AsyncClient, entrance: Entrance, database: Database
) -> None:
    async with database.transaction() as data:
        _, user = await data.users.all()
    checked = entrance.tokens._proofs.check

    async def check_slowly(who: User, given: Given) -> str:
        stored = await checked(who, given)
        async with database.transaction() as data:
            now = datetime.now(UTC)
            await data.users.give_password(user.id, "another hash", None, now)
        return stored

    entrance.tokens._proofs.check = check_slowly  # type: ignore[method-assign]
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    assert (await bo.post("/api/me/tokens", json=new)).status_code == 403
    assert (await entrance.tokens.of_user(user.id)) == []


async def test_nothing_opens_with_a_one_time_password(
    api: AsyncClient, entrance: Entrance
) -> None:
    made = await entrance.users.create_administrator("Ada")
    browser = another_browser(api)
    await _enter(browser, "Ada", made.password)
    assert (await browser.get("/api/projects")).status_code == 403
    assert (await browser.get("/api/users")).status_code == 403
    proof = {"password": made.password}
    new = {"name": "a trial", "days": 1, "proof": proof}
    assert (await browser.post("/api/me/tokens", json=new)).status_code == 403

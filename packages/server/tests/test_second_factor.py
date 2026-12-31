"""A user with a second factor needs it to sign in, and for what outlasts a session."""

from __future__ import annotations

import logging
import time
from base64 import b32decode
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from httpx import ASGITransport, AsyncClient, Response

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.leaving import ChatsLeftBehind
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.users import own_factors
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.own_factors import FactorRefusedError
from benethos_officina_server.domain.users.passkeys import Answer
from benethos_officina_server.domain.users.proofs import Given
from benethos_officina_server.domain.users.sessions import SessionLimits
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.web.who_asks import SignIn

pytestmark = pytest.mark.nobody_signed_in
PASSWORD = "a password of my own"
PATH = "/api/me/second-factor"


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session")


def _browser(api: AsyncClient) -> AsyncClient:
    """Another browser at the same server."""
    app = api._transport.app  # type: ignore[attr-defined]
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://127.0.0.1",
        headers={"Origin": "http://127.0.0.1"},
    )


async def _enter(
    browser: AsyncClient, name: str = "Ada", password: str = PASSWORD
) -> Any:
    body = {"name": name, "password": password}
    return (await browser.post("/api/session", json=body)).json()


async def _second(browser: AsyncClient, **given: str) -> Response:
    return await browser.post("/api/session/second-factor", json=given)


async def _new_user(api: AsyncClient, entrance: Entrance, name: str) -> AsyncClient:
    made = await entrance.users.create_administrator(name)
    browser = _browser(api)
    await _enter(browser, name, made.password)
    await browser.put("/api/me/password", json={"new_password": PASSWORD})
    return browser


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> AsyncClient:
    """The browser of a user without a second factor."""
    return await _new_user(api, entrance, "Ada")


class App:
    """An app of a person. It lets the server forget which codes were used."""

    def __init__(self, secret: str, tables: str) -> None:
        self._maker = TOTP(b32decode(secret), 6, SHA1(), 30)
        self._tables = tables
        # The code that it showed last. The next step of time has another one.
        self.shown = ""

    def code_of_now(self) -> str:
        self.shown = self._maker.generate(time.time()).decode()
        return self.shown

    def code(self) -> str:
        with psycopg.connect(self._tables) as connection:
            connection.execute("UPDATE apps SET last_step = 0")
        return self.code_of_now()


async def _add(
    browser: AsyncClient, tables: str, name: str = "a phone", **proof: str
) -> tuple[App, list[str] | None]:
    body = {"proof": {"password": PASSWORD} | proof}
    begun = await browser.post(f"{PATH}/apps/begin", json=body)
    assert begun.status_code == 200, begun.text
    app = App(begun.json()["secret"], tables)
    added = await browser.post(
        f"{PATH}/apps", json={"name": name, "code": app.code_of_now()}
    )
    assert added.status_code == 201, added.text
    return app, added.json()["codes"]


async def test_an_app_is_added_with_its_first_code(
    ada: AsyncClient, tables: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    nothing = {"devices": [], "apps": [], "recovery_codes_left": 0, "possible": True}
    assert (await ada.get(PATH)).json() == nothing
    proof = {"proof": {"password": PASSWORD}}
    begun = await ada.post(f"{PATH}/apps/begin", json=proof)
    assert begun.headers["cache-control"] == "no-store"
    secret, picture = begun.json()["secret"], begun.json()["picture"]
    assert picture.startswith("data:image/svg+xml")
    # Nothing is stored before the first code.
    assert (await ada.get(PATH)).json() == nothing
    right = App(secret, tables).code_of_now()
    wrong = f"{(int(right) + 1) % 1_000_000:06}"
    body = {"name": "a phone", "code": wrong}
    assert (await ada.post(f"{PATH}/apps", json=body)).status_code == 403
    added = await ada.post(f"{PATH}/apps", json=body | {"code": right})
    assert (added.status_code, added.headers["cache-control"]) == (201, "no-store")
    codes = added.json()["codes"]
    assert len(set(codes)) == 10
    found = (await ada.get(PATH)).json()
    assert [one["name"] for one in found["apps"]] == ["a phone"]
    assert found["recovery_codes_left"] == 10
    # What was begun is used up.
    assert (await ada.post(f"{PATH}/apps", json=body)).status_code == 409
    with psycopg.connect(tables) as connection:
        ((sealed,),) = connection.execute("SELECT secret FROM apps")
        hashes = connection.execute("SELECT code_hash FROM recovery_codes").fetchall()
    assert secret.encode() not in sealed
    assert len(hashes) == 10
    for one in (secret, right, *codes, *(code.replace("-", "") for code in codes)):
        assert one not in caplog.text


async def test_a_sign_in_takes_a_second_step(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    app, _ = await _add(ada, tables)
    browser = _browser(api)
    begun = await _enter(browser)
    assert begun["state"] == "second_factor_due"
    assert begun["ways"] == ["code", "recovery_code"]
    assert begun["user"]["name"] == "Ada"
    assert (await browser.get("/api/session")).json() == begun
    # The first step lets in nowhere.
    for method, path in (
        ("GET", "/api/projects"),
        ("GET", "/api/me"),
        ("PUT", "/api/me/password"),
        ("POST", f"{PATH}/apps/begin"),
    ):
        assert (await browser.request(method, path, json={})).status_code == 401
    # The code that added the app was used. It does not count again.
    refused = await _second(browser, code=app.shown)
    assert refused.status_code == 403
    assert refused.json() == {"detail": "The second factor is wrong."}
    done = await _second(browser, code=app.code())
    assert (done.json()["state"], done.json()["ways"]) == ("signed_in", [])
    assert (await browser.get("/api/projects")).status_code == 200
    # Nothing waits any more.
    assert (await _second(_browser(api), code=app.code())).status_code == 401
    found = (await browser.get(PATH)).json()["apps"][0]
    assert found["last_used"] is not None


async def test_a_sign_in_that_waits_ends_after_five_wrong_tries(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    app, codes = await _add(ada, tables)
    assert codes is not None
    browser = _browser(api)
    await _enter(browser)
    for _ in range(5):
        wrong = await _second(browser, recovery_code="00000-00000-00000")
        assert wrong.status_code == 403
    assert (await _second(browser, code=app.code())).status_code == 401
    assert (await browser.get("/api/session")).json()["state"] == "nobody"


async def test_wrong_codes_make_the_user_wait_and_a_recovery_code_does_not(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    app, codes = await _add(ada, tables)
    assert codes is not None
    browser = _browser(api)
    await _enter(browser)
    for _ in range(5):
        assert (await _second(browser, code="12345")).status_code == 403
    await _enter(browser)
    # The right code waits too, and is no try of this sign-in.
    for _ in range(6):
        waits = await _second(browser, code=app.code())
        assert waits.status_code == 429
        assert 0 < int(waits.headers["retry-after"]) <= 60
    typed = codes[0].lower().replace("-", " ")
    assert (await _second(browser, recovery_code=typed)).status_code == 200
    assert (await browser.get(PATH)).json()["recovery_codes_left"] == 9
    # Each of them counts once.
    await _enter(browser)
    assert (await _second(browser, recovery_code=codes[0])).status_code == 403


@pytest.mark.parametrize(
    "given",
    [{}, {"code": "123456", "recovery_code": "x"}, {"code": ""}, {"password": "x"}],
)
async def test_a_second_step_holds_one_way(
    ada: AsyncClient, given: dict[str, str]
) -> None:
    assert (await _second(ada, **given)).status_code == 422


async def test_a_proof_holds_the_second_factor_too(
    ada: AsyncClient, tables: str
) -> None:
    app, codes = await _add(ada, tables)
    assert codes is not None

    async def make(**proof: str) -> Response:
        body = {"name": "a trial", "days": 1, "proof": proof}
        return await ada.post("/api/me/tokens", json=body)

    right = app.code()
    for proof in (
        {"password": PASSWORD},
        {"password": PASSWORD, "code": "12345"},
        {"password": "a wrong password", "code": right},
        {"password": "a wrong password", "recovery_code": codes[0]},
    ):
        refused = await make(**proof)
        assert refused.status_code == 403
        detail = "The password or the second factor is wrong."
        assert refused.json() == {"detail": detail}
    # A wrong password used up neither the code nor the recovery code.
    assert (await make(password=PASSWORD, code=right)).status_code == 201
    assert (await make(password=PASSWORD, code=right)).status_code == 403
    assert (await make(password=PASSWORD, recovery_code=codes[0])).status_code == 201


async def test_a_wait_for_codes_is_no_wrong_password(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    app, codes = await _add(ada, tables)
    assert codes is not None
    browser = _browser(api)
    await _enter(browser)
    for _ in range(5):
        assert (await _second(browser, code="12345")).status_code == 403

    async def make(**proof: str) -> int:
        body = {"name": "a trial", "days": 1, "proof": {"password": PASSWORD} | proof}
        return (await ada.post("/api/me/tokens", json=body)).status_code

    # The password is right each time. Ten wrong ones would close the address.
    assert {await make(code=app.code()) for _ in range(12)} == {429}
    assert await make(recovery_code=codes[0]) == 201


class _Loop:
    """Stands in for the loop, and keeps what it is to call later."""

    def __init__(self) -> None:
        self.later: list[tuple[float, Callable[[], None]]] = []

    def call_later(self, seconds: float, call: Callable[[], None]) -> None:
        self.later.append((seconds, call))


async def test_the_secret_of_an_app_that_nobody_added_is_forgotten(
    ada: AsyncClient, entrance: Entrance, monkeypatch: pytest.MonkeyPatch
) -> None:
    loop = _Loop()
    stand_in = SimpleNamespace(get_running_loop=lambda: loop)
    monkeypatch.setattr(own_factors, "asyncio", stand_in)
    proof = {"proof": {"password": PASSWORD}}
    begun = entrance.factors._begun
    kept = []
    for _ in range(2):
        assert (await ada.post(f"{PATH}/apps/begin", json=proof)).status_code == 200
        kept += begun.values()
    assert [seconds for seconds, _ in loop.later] == [900, 900]
    first, second = (call for _, call in loop.later)
    # A second begin has a time of its own. The end of the first leaves it.
    first()
    assert list(begun.values()) == kept[1:]
    second()
    assert begun == {}


async def test_a_code_that_comes_after_the_time_is_refused(
    ada: AsyncClient, entrance: Entrance, tables: str
) -> None:
    """The loop can be late with forgetting the secret."""
    proof = {"proof": {"password": PASSWORD}}
    made = (await ada.post(f"{PATH}/apps/begin", json=proof)).json()
    ((session_id, begun),) = entrance.factors._begun.items()
    entrance.factors._begun[session_id] = replace(begun, until=datetime.now(UTC))
    body = {"name": "a phone", "code": App(made["secret"], tables).code_of_now()}
    late = await ada.post(f"{PATH}/apps", json=body)
    assert (late.status_code, "Begin again" in late.json()["detail"]) == (409, True)


async def test_a_change_ends_the_other_sessions(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    other = _browser(api)
    await _enter(other)
    first, codes = await _add(ada, tables)
    assert codes is not None
    assert (await other.get("/api/me")).status_code == 401
    _, none = await _add(ada, tables, "a tablet", code=first.code())
    assert none is None
    await _enter(other)
    assert (await _second(other, code=first.code())).status_code == 200
    apps = (await ada.get(PATH)).json()["apps"]
    for number, app in enumerate(apps):
        proof = {"password": PASSWORD, "recovery_code": codes[number]}
        path = f"{PATH}/apps/{app['id']}"
        gone = await ada.request("DELETE", path, json={"proof": proof})
        assert gone.status_code == 204
    assert (await other.get("/api/me")).status_code == 401
    # The recovery codes went with the last app.
    found = (await ada.get(PATH)).json()
    assert (found["apps"], found["recovery_codes_left"]) == ([], 0)
    assert (await _enter(other))["state"] == "signed_in"


async def test_new_recovery_codes_take_the_place_of_the_old_ones(
    ada: AsyncClient, tables: str
) -> None:
    async def make(**proof: str) -> Response:
        body = {"proof": {"password": PASSWORD} | proof}
        return await ada.post(f"{PATH}/recovery-codes", json=body)

    assert (await make()).status_code == 409
    app, old = await _add(ada, tables)
    assert old is not None
    made = await make(code=app.code())
    assert (made.status_code, made.headers["cache-control"]) == (200, "no-store")
    assert not set(made.json()["codes"]) & set(old)
    assert (await make(recovery_code=old[0])).status_code == 403
    assert (await make(recovery_code=made.json()["codes"][0])).status_code == 200


async def test_an_app_that_cannot_be_added_says_why(
    ada: AsyncClient, api: AsyncClient, tables: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = await _add(ada, tables)
    proof = {"proof": {"password": PASSWORD, "code": app.code()}}
    begun = await ada.post(f"{PATH}/apps/begin", json=proof)
    code = App(begun.json()["secret"], tables).code_of_now()
    # It belongs to the session that began it.
    other = _browser(api)
    await _enter(other)
    await _second(other, code=app.code())
    body = {"name": "A PHONE", "code": code}
    over = await other.post(f"{PATH}/apps", json=body)
    assert (over.status_code, "Begin again" in over.json()["detail"]) == (409, True)
    taken = await ada.post(f"{PATH}/apps", json=body)
    assert (taken.status_code, "already" in taken.json()["detail"]) == (409, True)
    monkeypatch.setattr(own_factors, "_MOST", 1)
    full = await ada.post(f"{PATH}/apps", json=body | {"name": "a tablet"})
    assert (full.status_code, "at most 1" in full.json()["detail"]) == (409, True)


async def test_a_second_factor_needs_a_session(
    ada: AsyncClient, entrance: Entrance, database: Database
) -> None:
    """A token has none. No path of the server lets one come this far."""
    async with database.transaction() as data:
        (user,) = await data.users.all()
    asks = SignedIn(None, user, password_due=False)
    given = Given("127.0.0.1", PASSWORD)
    answer = Answer("localhost", "http://localhost", {})
    factors = entrance.factors
    for asked in (
        factors.begin_app(asks, given),
        factors.add_app(asks, "a phone", "123456", given.address),
        factors.begin_device(asks, given, "localhost"),
        factors.add_device(asks, "a key", answer, given.address),
        factors.ask_for_proof(asks, "localhost"),
    ):
        with pytest.raises(FactorRefusedError, match="needs a session"):
            await asked


async def test_nobody_removes_the_app_of_another_user(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance, tables: str
) -> None:
    await _add(ada, tables)
    app_id = (await ada.get(PATH)).json()["apps"][0]["id"]
    bo = await _new_user(api, entrance, "Bo")
    proof = {"proof": {"password": PASSWORD}}
    for one in (app_id, uuid4()):
        answer = await bo.request("DELETE", f"{PATH}/apps/{one}", json=proof)
        assert answer.status_code == 404
    assert len((await ada.get(PATH)).json()["apps"]) == 1


async def test_a_one_time_password_does_not_get_around_the_second_factor(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance, tables: str
) -> None:
    app, _ = await _add(ada, tables)
    given = await entrance.users.give_one_time_password("Ada")
    browser = _browser(api)
    begun = await _enter(browser, "Ada", given.password)
    assert begun["state"] == "second_factor_due"
    new = {"new_password": "another one of my own"}
    assert (await browser.put("/api/me/password", json=new)).status_code == 401
    # It is used up with the second step, and not before.
    assert (await _enter(browser, "Ada", given.password))["state"] == begun["state"]
    due = await _second(browser, code=app.code())
    assert due.json()["state"] == "password_due"
    assert (await browser.put("/api/me/password", json=new)).status_code == 200
    again = {"name": "Ada", "password": given.password}
    assert (await browser.post("/api/session", json=again)).status_code == 403


async def test_a_password_from_an_administrator_ends_the_wait_for_codes(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance, tables: str
) -> None:
    """Somebody else knew the password and tried codes until the user had to wait."""
    bo = await _new_user(api, entrance, "Bo")
    app, _ = await _add(bo, tables)
    thief = _browser(api)
    await _enter(thief, "Bo")
    for _ in range(5):
        assert (await _second(thief, code="12345")).status_code == 403
    await _enter(thief, "Bo")
    assert (await _second(thief, code=app.code())).status_code == 429
    users = (await ada.get("/api/users")).json()["users"]
    path = f"/api/users/{next(one['id'] for one in users if one['name'] == 'Bo')}"
    proof = {"proof": {"password": PASSWORD}}
    given = await ada.post(f"{path}/password", json=proof)
    new = given.json()["password"]
    assert (await _enter(bo, "Bo", new))["state"] == "second_factor_due"
    assert (await _second(bo, code=app.code())).status_code == 200


async def test_a_new_password_ends_a_sign_in_that_waits(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance, tables: str
) -> None:
    app, _ = await _add(ada, tables)
    browser = _browser(api)
    await _enter(browser)
    await entrance.users.give_one_time_password("Ada")
    assert (await _second(browser, code=app.code())).status_code == 401


async def test_signing_out_ends_a_sign_in_that_waits(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    app, _ = await _add(ada, tables)
    browser = _browser(api)
    await _enter(browser)
    kept = browser.cookies["officina_session"]
    await browser.delete("/api/session")
    browser.cookies.set("officina_session", kept, path="/api")
    assert (await _second(browser, code=app.code())).status_code == 401


async def test_an_administrator_takes_a_second_factor_away(
    ada: AsyncClient, api: AsyncClient, entrance: Entrance, tables: str
) -> None:
    bo = await _new_user(api, entrance, "Bo")
    body = {"name": "a trial", "days": 1, "proof": {"password": PASSWORD}}
    assert (await bo.post("/api/me/tokens", json=body)).status_code == 201
    await _add(bo, tables)
    users = (await ada.get("/api/users")).json()["users"]
    account = next(one for one in users if one["name"] == "Bo")
    assert account["second_factors"] == ["a phone"]
    path = f"/api/users/{account['id']}/second-factor"

    async def tokens() -> int:
        listed = (await ada.get("/api/users")).json()["users"]
        return sum(len(one["tokens"]) for one in listed)

    wrong = {"proof": {"password": "a wrong password"}}
    assert (await ada.request("DELETE", path, json=wrong)).status_code == 403
    proof = {"proof": {"password": PASSWORD}}
    assert (await ada.request("DELETE", path, json=proof)).status_code == 204
    assert (await bo.get("/api/me")).status_code == 401
    assert (await _enter(bo, "Bo"))["state"] == "signed_in"
    # The command at the server does the same. Both end the tokens.
    assert await tokens() == 0
    assert (await bo.post("/api/me/tokens", json=body)).status_code == 201
    await _add(bo, tables)
    assert await tokens() == 1
    assert await entrance.users.reset_second_factor("bo") == "Bo"
    assert await tokens() == 0
    assert (await _enter(bo, "Bo"))["state"] == "signed_in"
    record = (await bo.get("/api/me/sign-ins", params={"most": 100})).json()["entries"]
    taken = [one for one in record if one["kind"] == "factors_taken_away"]
    assert [one["by"] and one["by"]["name"] for one in taken] == [None, "Ada"]
    # A user with a second factor can be removed.
    await _add(bo, tables)
    gone = await ada.request("DELETE", f"/api/users/{account['id']}", json=proof)
    assert gone.status_code == 204


async def test_the_record_tells_of_the_second_factor(
    ada: AsyncClient, api: AsyncClient, tables: str
) -> None:
    _, codes = await _add(ada, tables)
    assert codes is not None
    browser = _browser(api)
    await _enter(browser)
    await _second(browser, code="12345")
    await _second(browser, recovery_code=codes[0])
    page = await browser.get("/api/me/sign-ins", params={"most": 4})
    entries = page.json()["entries"]
    assert [(one["kind"], one["about"]) for one in entries] == [
        ("signed_in", None),
        ("recovery_code_used", None),
        ("refused", None),
        ("factor_added", "a phone"),
    ]


async def test_without_a_key_nobody_gets_around_a_second_factor(
    ada: AsyncClient,
    database: Database,
    tables: str,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
) -> None:
    app, codes = await _add(ada, tables)
    assert codes is not None
    # The server starts again without the file that holds the key.
    chats = ChatsLeftBehind(live, tasks, catalog)
    entrance = Entrance(database, SessionLimits(), None, chats)
    step = await entrance.sessions.begin("Ada", PASSWORD, "127.0.0.1", "", "")
    waiting = await entrance.sessions.waiting(step.secret, "")
    assert waiting is not None
    assert waiting.ways == ()
    user = waiting.user
    assert not (await entrance.factors.read(user.id)).possible
    # The command lets the user in again.
    await entrance.users.reset_second_factor("Ada")
    session = await entrance.sessions.begin("Ada", PASSWORD, "127.0.0.1", "", "")
    assert await entrance.sessions.find(session.secret, used=False) is not None

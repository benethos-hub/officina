"""One check in front of every path asks for the right that the path names."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, NamedTuple, cast
from uuid import UUID, uuid4

import pytest
from starlette.responses import PlainTextResponse
from starlette.types import Message, Receive, Scope, Send
from starlette.websockets import WebSocket

from benethos_officina_common.users import Access, Role
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.shared.places import Place, Thing
from benethos_officina_server.shared.users import User
from benethos_officina_server.web.app import without_parts
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.who_may import THINGS, WhoMay

# What somebody has in a project of somebody else counts on this side alone.
pytestmark = pytest.mark.projects("private")
ROUTER = without_parts().router
IDS: dict[str, Any] = {name: uuid4() for name in THINGS} | {"number": 7}
REACHED = "reached"


class Told(NamedTuple):
    """An answer. A live connection closes with a code and a reason."""

    status: int
    text: str


class Front:
    """The check, with an application behind it that answers everything."""

    def __init__(self, asks: SignedIn | None, place: Place | None = None) -> None:
        self._asks = asks
        self._place = place
        self._check = WhoMay(self._behind, ROUTER, cast(Places, self))
        # What was looked for, and the places that the application behind it knows.
        self.looked_for: list[tuple[Thing, UUID | int]] = []
        self.known: list[Place | None] = []

    async def of(self, thing: Thing, id_: UUID | int, *, by: UUID) -> Place | None:
        """Stand for the search. Every id leads to the same place."""
        assert self._asks is not None
        assert by == self._asks.user.id
        self.looked_for.append((thing, id_))
        return self._place

    async def _behind(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.known.append(scope["state"].get("place"))
        if scope["type"] == "http":
            await PlainTextResponse(REACHED)(scope, receive, send)
            return
        connection = WebSocket(scope, receive, send)
        await connection.accept()
        await connection.close(200, REACHED)

    async def ask(self, act: str, **given: Any) -> Told:
        """Ask for a path as the list names it. Nothing may read the body."""
        method, path = act.split()
        # What else a path is given is no id of a thing.
        rest = {"name": "fees.csv"} | dict.fromkeys(
            ("removed_id", "user_id", "session_id", "token_id", "app_id", "device_id"),
            uuid4(),
        )
        live = method == "LIVE"
        scope: Scope = {
            "type": "websocket" if live else "http",
            "path": path.format(**(rest | IDS | given)),
            "headers": [],
            "query_string": b"",
            "state": {"signed_in": self._asks},
        }
        if not live:
            scope["method"] = method
        sent: list[Message] = []

        async def receive() -> Message:
            assert live, "the body is read"
            return {"type": "websocket.connect"}

        async def send(message: Message) -> None:
            sent.append(message)

        await self._check(scope, receive, send)
        first, last = sent
        if live:
            # A browser is told the code only when the connection was accepted.
            assert first["type"] == "websocket.accept"
            return Told(last["code"], last["reason"])
        return Told(first["status"], last["body"].decode())


def _asks(role: Role = Role.USER, *, token: bool = False) -> SignedIn:
    now = datetime.now(UTC)
    user = User(
        uuid4(),
        "Bo",
        role=role,
        active=True,
        one_time_until=None,
        password_set_at=now,
        created_at=now,
        last_sign_in_at=None,
    )
    return SignedIn(None if token else uuid4(), user, password_due=False)


def _expected(act: str, status: int) -> int:
    """Return what a path answers. A live connection tells a refusal by its code."""
    return 4000 + status if act.startswith("LIVE") and status != 200 else status


# What one is told at something of another user, by the right that the path needs.
@pytest.mark.parametrize(
    ("access", "told"),
    [
        (None, {Right.READ: 404, Right.OPERATE: 404, Right.OWN: 404}),
        (Access.READ, {Right.READ: 200, Right.OPERATE: 403, Right.OWN: 403}),
        (Access.WRITE, {Right.READ: 200, Right.OPERATE: 200, Right.OWN: 403}),
    ],
)
@pytest.mark.parametrize("role", Role)
async def test_every_path_asks_for_the_right_that_it_needs(
    role: Role, access: Access | None, told: dict[Right, int]
) -> None:
    other = Place(project_id=uuid4(), owner_id=uuid4(), access=access)
    front = Front(_asks(role), other)
    told = told | {Right.SIGN_IN: 200, Right.NOTHING: 200}
    told[Right.ADMINISTER] = 200 if role == Role.ADMINISTRATOR else 403
    for act, needs in PATHS.items():
        assert (await front.ask(act)).status == _expected(act, told[needs.right]), act


async def test_the_owner_reaches_every_path() -> None:
    asks = _asks(Role.ADMINISTRATOR)
    own = asks.user.id
    for place in (Place(owner_id=own), Place(project_id=uuid4(), owner_id=own)):
        front = Front(asks, place)
        for act in PATHS:
            assert (await front.ask(act)) == (200, REACHED), act
            # What follows a live connection can ask whose it is.
            at_a_place = any(f"{{{name}}}" in act for name in THINGS)
            assert front.known.pop() == (place if at_a_place else None), act


@pytest.mark.projects("open")
async def test_while_projects_are_open_every_user_reaches_every_path_of_each() -> None:
    front = Front(_asks(), Place(project_id=uuid4(), owner_id=uuid4()))
    for act, needs in PATHS.items():
        status = 403 if needs.right == Right.ADMINISTER else 200
        assert (await front.ask(act)).status == status, act


async def test_an_id_is_looked_up_as_what_its_name_says() -> None:
    front = Front(_asks())
    for name, (thing, unknown) in THINGS.items():
        act = next(one for one in PATHS if f"{{{name}}}" in one)
        status, text = await front.ask(act)
        assert (status, json.loads(text)) == (404, {"detail": unknown})
        assert front.looked_for.pop() == (thing, IDS[name])
    status, text = await front.ask("LIVE /api/live/runs/{run_id}")
    assert (status, text) == (4404, THINGS["run_id"][1])


async def test_a_token_is_refused_before_anything_is_looked_up() -> None:
    asks = _asks(Role.ADMINISTRATOR, token=True)
    front = Front(asks, Place(owner_id=asks.user.id))
    for act, needs in PATHS.items():
        front.looked_for.clear()
        told = await front.ask(act)
        if needs.token:
            assert told == (200, REACHED), act
        else:
            assert (told.status, front.looked_for) == (403, []), act


async def test_without_a_sign_in_the_paths_of_the_sign_in_alone_are_reached() -> None:
    front = Front(None, Place(project_id=uuid4()))
    for act, needs in PATHS.items():
        status = 200 if needs.right == Right.NOTHING else _expected(act, 401)
        assert (await front.ask(act)).status == status, act
    assert front.looked_for == []


@pytest.mark.parametrize(
    "act", ["GET /api/config", "GET /api/runs/{run_id}", "LIVE /api/live/changes"]
)
async def test_a_path_that_names_no_right_is_refused(
    act: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    asks = _asks(Role.ADMINISTRATOR)
    front = Front(asks, Place(owner_id=asks.user.id))
    assert (await front.ask(act)).status == 200
    monkeypatch.delitem(cast(dict[str, Any], PATHS), act)
    assert (await front.ask(act)).status == _expected(act, 403)
    assert f"{act} names no right" in caplog.messages


@pytest.mark.parametrize(
    "act", ["GET /api/no", "GET /api/config/", "PUT /api/config", "LIVE /api/live/no"]
)
async def test_what_no_route_has_is_left_to_the_application(act: str) -> None:
    assert await Front(None).ask(act) == (200, REACHED)


async def test_head_needs_what_get_needs() -> None:
    """The framework answers it with what answers ``GET``."""
    asks = _asks()
    front = Front(asks, Place(project_id=uuid4(), owner_id=asks.user.id))
    assert (await front.ask("HEAD /api/users")).status == 403
    assert (await front.ask("HEAD /api/runs/{run_id}")).status == 200
    assert front.looked_for == [("run", IDS["run_id"])]
    assert (await Front(_asks()).ask("HEAD /api/runs/{run_id}")).status == 404


@pytest.mark.parametrize(
    ("act", "wrong", "kind"),
    [
        ("GET /api/runs/{run_id}", {"run_id": "sesame"}, "uuid_parsing"),
        ("GET /api/points/{number}", {"number": "sesame"}, "int_parsing"),
        ("GET /api/points/{number}", {"number": 0}, "greater_than_equal"),
        ("GET /api/points/{number}", {"number": 2**63}, "less_than_equal"),
    ],
)
async def test_what_is_no_id_is_refused_by_its_field(
    act: str, wrong: dict[str, Any], kind: str
) -> None:
    front = Front(_asks(), Place(project_id=uuid4()))
    status, text = await front.ask(act, **wrong)
    (problem,) = json.loads(text)["detail"]
    assert (status, problem["type"]) == (422, kind)
    assert problem["loc"] == ["path", *wrong]
    assert problem.keys() == {"type", "loc", "msg"}
    assert "sesame" not in text
    assert front.looked_for == []


async def test_a_live_connection_says_that_its_address_holds_no_id() -> None:
    front = Front(_asks(), Place(project_id=uuid4()))
    told = await front.ask("LIVE /api/live/runs/{run_id}", run_id="sesame")
    assert told == (4422, "The address holds no id.")


@pytest.mark.parametrize(
    ("act", "reason"),
    [
        ("POST /api/runs/{run_id}/stop", "You may only read this."),
        ("PATCH /api/projects/{project_id}", "Only the owner does this."),
        ("GET /api/users", "Only an administrator does this."),
    ],
)
async def test_a_refusal_says_who_may(act: str, reason: str) -> None:
    place = Place(project_id=uuid4(), owner_id=uuid4(), access=Access.READ)
    status, text = await Front(_asks(), place).ask(act)
    assert (status, json.loads(text)) == (403, {"detail": reason})

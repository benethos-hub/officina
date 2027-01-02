"""A user sees the own chats alone. Another one gets the answer of what is not there."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient, Response
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.messaging.turns import Task
from benethos_officina_common.states import AgentState, PointLevel
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.rights import UserGoneError
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.signs import Signs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.users import end_all
from benethos_officina_server.shared.memory import NewPoint
from benethos_officina_server.web.app import MOST_IN_A_REQUEST
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.who_may import THINGS
from given_browsers import PASSWORD, first_sign_in
from given_chats import OF_A_CHAT, WENT_ALONG, chat_that_waits, nowhere, told

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
COOKIE = "officina_session"
PROOF = {"password": PASSWORD}
WHY = {"reason": "So."}

# Every path of the server that names something by its id. A live connection has a
# test of its own.
AT_AN_ID = [
    act
    for act in PATHS
    if any(f"{{{name}}}" in act for name in THINGS) and not act.startswith("LIVE")
]


class Person:
    """What the page or a program of a user asks."""

    def __init__(self, api: AsyncClient, **headers: str) -> None:
        self.browser = AsyncClient(
            transport=ASGITransport(app=api._transport.app),  # type: ignore[attr-defined]
            base_url="http://127.0.0.1",
            headers=headers or OWN,
        )

    async def enter(self, name: str, password: str) -> Person:
        await first_sign_in(self.browser, name, password)
        return self

    async def ask(self, act: str, body: Any = None, **ids: Any) -> Response:
        method, path = act.split()
        return await self.browser.request(method, path.format(**ids), json=body)

    async def read(self, path: str, **query: Any) -> Any:
        answer = await self.browser.get(path, params=query)
        assert answer.is_success, (path, answer.text)
        return answer.json()

    async def begin(self, text: str, *files: str) -> str:
        body = {"text": text, "attachments": files}
        answer = await self.browser.post("/api/chats", json=body)
        assert answer.status_code == 201, answer.text
        return str(answer.json()["id"])

    async def send(self, name: str) -> str:
        answer = await self.browser.post(f"/api/files/{name}", content=b"1;2")
        return str(answer.json()["id"])

    @property
    def signed(self) -> dict[str, str]:
        """What a live connection sends."""
        token = self.browser.headers.get("Authorization")
        if token is not None:
            return {"Authorization": token}
        return {"Cookie": f"{COOKIE}={self.browser.cookies[COOKIE]}"}


@dataclass
class People:
    """Ada manages the users. Bo and Cy do not. A program works for Bo."""

    ada: Person
    bo: Person
    cy: Person
    program: Person
    ids: dict[str, UUID] = field(default_factory=dict)


@pytest.fixture
async def people(api: AsyncClient, entrance: Entrance) -> AsyncIterator[People]:
    made = await entrance.users.create_administrator("Ada")
    ada = await Person(api).enter("Ada", made.password)
    others, ids = [], {}
    for name in ("Bo", "Cy"):
        new = await ada.ask("POST /api/users", {"name": name, "proof": PROOF})
        others.append(await Person(api).enter(name, new.json()["password"]))
        ids[name] = UUID(new.json()["user"]["id"])
    bo, cy = others
    token = {"name": "a trial", "days": 1, "proof": PROOF}
    value = (await bo.ask("POST /api/me/tokens", token)).json()["value"]
    people = People(ada, bo, cy, Person(api, Authorization=f"Bearer {value}"), ids=ids)
    yield people
    for one in (ada, bo, cy, people.program):
        await one.browser.aclose()


Work = Callable[[UUID], Awaitable[Any]]


@pytest.fixture
async def chat(people: People, work: Work, database: Database) -> dict[str, Any]:
    """The ids of a chat of Bo, with a file and an agent that waits."""
    return await chat_that_waits(people.bo.browser, work, database)


@pytest.fixture
async def number(people: People, chat: dict[str, Any], database: Database) -> int:
    """The number of a point of the agent of the chat.

    No agent of a chat has a memory today, so the test stores the point itself.
    """
    made = await people.ada.ask("POST /api/projects", {"name": "parking"})
    async with database.transaction() as data:
        return await data.points.add(
            NewPoint(
                level=PointLevel.AGENT,
                project_id=UUID(made.json()["id"]),
                thread_id=UUID(chat["chat_id"]),
                agent_id=chat["agent_id"],
                turn=1,
                kind=PointKind.FACT,
                text="A pump is loud.",
                found_by=chat["agent_id"],
            )
        )


def test_every_path_to_something_of_a_chat_is_tried() -> None:
    names = ("{chat_id}", "{run_id}", "{agent_id}", "{file_id}")
    found = {act for act in AT_AN_ID if any(one in act for one in names)}
    assert found == OF_A_CHAT.keys()


async def test_for_another_user_a_chat_does_not_exist(
    people: People, chat: dict[str, Any], number: int
) -> None:
    ids = chat | {"number": number}
    before = await people.bo.read(f"/api/chats/{chat['chat_id']}")
    for act in AT_AN_ID:
        nothing = told(await people.cy.ask(act, **nowhere()))
        assert nothing[0] == 404, act
        for other in (people.ada, people.cy):
            for body in (OF_A_CHAT.get(act), {"wrong": 1}):
                assert told(await other.ask(act, body, **ids)) == nothing, act
    # None of it changed anything.
    assert await people.bo.read(f"/api/chats/{chat['chat_id']}") == before
    # For its owner it is no thread and no project either.
    for act in AT_AN_ID:
        if "{thread_id}" in act or "{project_id}" in act:
            assert (await people.bo.ask(act, **ids)).status_code == 404, act
    # The owner reaches it with a token too.
    for act, body in OF_A_CHAT.items():
        answer = await people.program.ask(act, body, **ids)
        assert (answer.status_code == 404) == (act == WENT_ALONG), (act, answer.text)


async def test_a_program_reaches_the_chats_that_its_user_was_given(
    people: People,
) -> None:
    cy, program = people.cy, people.program
    ids = {"chat_id": await cy.begin("Boilers"), "user_id": people.ids["Bo"]}
    members = "/api/chats/{chat_id}/members"
    one = f"{members}/{{user_id}}"
    acts: list[tuple[str, Any]] = [
        ("GET /api/chats/{chat_id}", None),
        ("POST /api/chats/{chat_id}/runs", {"text": "Two"}),
        ("PATCH /api/chats/{chat_id}", {"title": "Pumps"}),
    ]
    for access, answers in (("read", [200, 403, 403]), ("write", [200, 201, 403])):
        given = await cy.ask(f"PUT {one}", {"access": access}, **ids)
        assert given.is_success, given.text
        for (act, body), status in zip(acts, answers, strict=True):
            answer = await program.ask(act, body, **ids)
            assert answer.status_code == status, (act, access, answer.text)
        # Who has access is for the page alone.
        for act in (f"GET {members}", f"PUT {one}", f"DELETE {one}"):
            refused = await program.ask(act, {"access": "write"}, **ids)
            assert refused.status_code == 403, act
            assert refused.json() == {"detail": "A token does not reach this."}, act


async def test_nothing_that_another_user_sends_is_read(
    people: People, chat: dict[str, Any]
) -> None:
    """The one who has the chat is told what is wrong with it."""
    path = f"/api/chats/{chat['chat_id']}/runs"
    as_json = {"Content-Type": "application/json"}
    read = []

    async def sending(content: bytes, *, ends: bool = True) -> AsyncIterator[bytes]:
        read.append(content)
        yield content
        if not ends:
            await asyncio.Event().wait()

    nothing = told(await people.cy.ask("GET /api/chats/{chat_id}", **nowhere()))
    for content, status in (
        (b'{"text": "Two"}', 201),
        (b'{"words": "Two"}', 422),
        (b'{"text": ', 422),
        (b'{"text": "' + b"x" * MOST_IN_A_REQUEST + b'"}', 413),
    ):
        for ends in (True, False):
            for other in (people.ada, people.cy):
                async with asyncio.timeout(5):
                    answer = await other.browser.post(
                        path, content=sending(content, ends=ends), headers=as_json
                    )
                assert told(answer) == nothing, content[:20]
        assert read == []
        answer = await people.bo.browser.post(
            path, content=sending(content), headers=as_json
        )
        assert (answer.status_code, len(read)) == (status, 1), content[:20]
        read.clear()


async def test_a_point_of_an_agent_of_a_chat_is_for_its_user(
    people: People, number: int
) -> None:
    for owner in (people.bo, people.program):
        assert (await owner.read(f"/api/points/{number}"))["text"] == "A pump is loud."


async def test_the_lists_hold_the_own_chats_alone(
    people: People, chat: dict[str, Any]
) -> None:
    chat_id, run_id = chat["chat_id"], chat["run_id"]
    of_cy = await people.cy.begin("Heat pumps too")

    async def lists(person: Person) -> list[Any]:
        page = await person.read("/api/chats")
        found = await person.read("/api/search", text="heat", most=1)
        titled = await person.read("/api/chats", title="heat")
        runs = await person.read("/api/runs")
        at_work = await person.read("/api/runs", at_work=True)
        waiting = await person.read("/api/waiting")
        return [
            [one["id"] for one in page["chats"]],
            (page["by_age"]["every"], titled["by_age"]["every"]),
            ([one["id"] for one in found["chats"]["hits"]], found["chats"]["more"]),
            [one["thread_id"] for one in runs],
            [one["thread_id"] for one in at_work],
            sorted((one["run_id"], one["command"] is None) for one in waiting),
        ]

    whole = [[chat_id], (1, 1), ([chat_id], False), [chat_id], [chat_id]]
    # A command and a question wait there.
    whole += [[(run_id, False), (run_id, True)]]
    assert await lists(people.bo) == whole
    assert await lists(people.program) == whole
    cy = [[of_cy], (1, 1), ([of_cy], False), [of_cy], [of_cy], []]
    assert await lists(people.cy) == cy
    assert await lists(people.ada) == [[], (0, 0), ([], False), [], [], []]
    # The place after a chat of somebody else is no place.
    after = await people.cy.browser.get("/api/chats", params={"after": chat_id})
    behind = await people.cy.browser.get("/api/chats", params={"after": str(uuid4())})
    assert told(after) == told(behind)
    assert after.status_code == 404
    # Neither is a run of it.
    behind = await people.cy.browser.get("/api/runs", params={"after": run_id})
    assert behind.status_code == 404


async def test_a_pause_in_a_chat_is_ended_by_the_one_who_has_the_chat(
    people: People, work: Work
) -> None:
    chat_id = await people.bo.begin("Heat pumps")
    (run,) = (await people.bo.read(f"/api/chats/{chat_id}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.pause(reason="money")
    path, every = "/api/waiting/pauses", "POST /api/agents/go-on"
    (pause,) = await people.bo.read(path)
    assert (pause["thread_id"], pause["project_id"]) == (chat_id, None)
    for other in (people.ada, people.cy):
        assert await other.read(path) == []
        assert (await other.ask(every, {"reason": "money"})).status_code == 204
        assert await family.state() == AgentState.PAUSED
    assert (await people.program.ask(every, {"reason": "money"})).status_code == 204
    assert await family.state() == AgentState.READY


async def test_a_file_that_waits_is_read_by_the_one_who_sent_it(
    people: People,
) -> None:
    path = f"/api/files/{await people.bo.send('plan.csv')}/content"
    assert (await people.program.browser.get(path)).content == b"1;2"
    for other in (people.ada, people.cy):
        assert (await other.browser.get(path)).status_code == 404


async def test_a_chat_in_a_project_is_seen_by_those_who_read_the_project(
    people: People, work: Work, give_access: Any
) -> None:
    file_id = await people.bo.send("plan.csv")
    chat_id = await people.bo.begin("Heat pumps", file_id)
    (run,) = (await people.bo.read(f"/api/chats/{chat_id}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.finish(family.root, "Loud.")
    move = {"new_project": {"name": "pumps"}}
    act = "POST /api/chats/{chat_id}/move"
    moved = (await people.bo.ask(act, move, chat_id=chat_id)).json()
    await give_access(UUID(moved["project_id"]), people.ids["Cy"], Access.READ)
    for person in (people.cy, people.bo):
        (seen,) = await person.read(f"/api/threads/{chat_id}/runs")
        assert (seen["id"], seen["answer"]) == (run["id"], "Loud.")
        assert (await person.read(f"/api/runs/{run['id']}"))["id"] == run["id"]
        content = await person.browser.get(f"/api/files/{file_id}/content")
        assert content.content == b"1;2"


async def test_a_chat_that_moved_is_still_a_place_in_the_list(
    people: People, work: Work
) -> None:
    older = await people.bo.begin("Older")
    newer = await people.bo.begin("Newer")
    (run,) = (await people.bo.read(f"/api/chats/{newer}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.finish(family.root, "Done.")
    move = {"new_project": {"name": "pumps"}}
    act = "POST /api/chats/{chat_id}/move"
    assert (await people.bo.ask(act, move, chat_id=newer)).is_success
    page = await people.bo.read("/api/chats", after=newer)
    assert [one["id"] for one in page["chats"]] == [older]
    other = await people.cy.browser.get("/api/chats", params={"after": newer})
    assert other.status_code == 404
    # A thread that never was a chat is no place.
    (project,) = await people.bo.read("/api/projects")
    threads = await people.bo.read(f"/api/projects/{project['id']}/threads")
    (console,) = [one for one in threads if one["id"] != newer]
    never = await people.bo.browser.get("/api/chats", params={"after": console["id"]})
    assert never.status_code == 404


async def test_what_is_written_after_a_move_leaves_the_place_of_a_chat(
    people: People, work: Work
) -> None:
    older = await people.bo.begin("Older")
    moving = await people.bo.begin("Moving")
    await people.bo.begin("Newest")
    (run,) = (await people.bo.read(f"/api/chats/{moving}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.finish(family.root, "Done.")
    move = {"new_project": {"name": "pumps"}}
    act = "POST /api/chats/{chat_id}/move"
    assert (await people.bo.ask(act, move, chat_id=moving)).is_success
    act = "POST /api/threads/{thread_id}/runs"
    text = {"task": "And the noise?"}
    assert (await people.bo.ask(act, text, thread_id=moving)).is_success
    page = await people.bo.read("/api/chats", after=moving)
    assert [one["id"] for one in page["chats"]] == [older]


async def _news(connection: Any, last: str) -> list[dict[str, Any]]:
    """Return what came until the project with this id was told of, without it."""
    found = []
    async with asyncio.timeout(10):
        while (one := json.loads(await connection.recv())).get("project_id") != last:
            found.append(one)
    return found


async def test_the_news_of_a_chat_reach_its_user_alone(
    people: People,
    address: str,
    work: Work,
    database: Database,
    live: Any,
    give_access: Any,
) -> None:
    def follow(person: Person) -> connect:
        there = f"{address}/api/live/changes"
        return connect(there, additional_headers=person.signed)

    async with (
        follow(people.bo) as bo,
        follow(people.program) as program,
        follow(people.cy) as cy,
        follow(people.ada) as ada,
    ):
        chat_id = await people.bo.begin("Heat pumps")
        (run,) = (await people.bo.read(f"/api/chats/{chat_id}"))["runs"]
        family = await work(UUID(run["id"]))
        sign = RequestSign(
            run_id=family.run_id,
            agent_id=family.root,
            turn=1,
            phase="thinks",
            seconds=2,
            tokens=9,
        )
        await Signs(database, live).take(sign)
        # A page that is opened later learns of the request that runs.
        async with follow(people.bo) as later, follow(people.cy) as other:
            async with asyncio.timeout(10):
                first = json.loads(await later.recv())
            assert first["kind"] == "request_at_work"
            await family.ask(family.root)
            await family.wait("ask")
            made = await people.ada.ask("POST /api/projects", {"name": "parking"})
            last = made.json()["id"]
            for user_id in people.ids.values():
                await give_access(UUID(last), user_id, Access.READ)
            # Everyone hears of this change, so what came before it is all there was.
            path = f"PATCH /api/projects/{last}"
            assert (await people.ada.ask(path, {"description": "Cars."})).is_success
            assert await _news(other, last) == []
        for connection in (cy, ada):
            assert await _news(connection, last) == []
        for connection in (bo, program):
            news = await _news(connection, last)
            assert {one.get("what", one.get("kind")) for one in news} == {
                "thread",
                "run",
                "waiting",
                "request_at_work",
            }
            assert {one["thread_id"] for one in news if one.get("thread_id")} == {
                chat_id
            }


async def test_a_run_of_a_chat_is_followed_by_its_user_alone(
    people: People, address: str, chat: dict[str, Any]
) -> None:
    async def closed(person: Person, run_id: Any) -> tuple[int, str]:
        there = f"{address}/api/live/runs/{run_id}"
        async with connect(there, additional_headers=person.signed) as connection:
            with pytest.raises(ConnectionClosed) as end:
                async with asyncio.timeout(5):
                    await connection.recv()
        assert end.value.rcvd is not None
        return end.value.rcvd.code, end.value.rcvd.reason

    for other in (people.ada, people.cy):
        # The place after which it begins is not looked at either.
        for after in ("", "?after=sesame"):
            refused = await closed(other, f"{chat['run_id']}{after}")
            assert refused == await closed(other, f"{uuid4()}{after}")
            assert refused[0] == 4404
    there = f"{address}/api/live/runs/{chat['run_id']}"
    for owner in (people.bo, people.program):
        async with connect(there, additional_headers=owner.signed) as connection:
            async with asyncio.timeout(5):
                assert json.loads(await connection.recv())["run_id"] == chat["run_id"]


async def _states(database: Database, thread_id: str) -> list[str]:
    async with database.transaction() as data:
        return [one.state.value for one in await data.runs.of_thread(UUID(thread_id))]


# How a user goes for good or for a while. Both close the chats for everybody.
GOES = pytest.mark.parametrize(
    ("act", "body"),
    [("DELETE", {"proof": PROOF}), ("PATCH", {"switched_off": True})],
    ids=["removed", "switched off"],
)


@GOES
async def test_what_works_in_the_chats_of_a_user_who_goes_is_stopped(
    act: str,
    body: dict[str, Any],
    people: People,
    chat: dict[str, Any],
    database: Database,
    live: Live,
    tasks: Tasks,
    published: list[Task],
    give_access: Any,
) -> None:
    bo, own = people.bo, chat["chat_id"]
    for text in ("Two", "Three"):
        await bo.ask("POST /api/chats/{chat_id}/runs", {"text": text}, chat_id=own)
    second = await bo.begin("Not taken by a worker yet")
    (run,) = (await people.bo.read(f"/api/chats/{second}"))["runs"]
    others = await people.cy.begin("Boilers")
    # What works in a project is of more than one user. It goes on.
    project = (await people.cy.ask("POST /api/projects", {"name": "parking"})).json()
    await give_access(UUID(project["id"]), people.ids["Bo"], Access.WRITE)
    path = f"POST /api/projects/{project['id']}/threads"
    fees = (await bo.ask(path, {"title": "Fees"})).json()["id"]
    path = f"POST /api/threads/{fees}/runs"
    assert (await bo.ask(path, {"task": "Find the fees."})).status_code == 201
    go = f"{act} /api/users/{people.ids['Bo']}"

    if act == "DELETE":
        refused = await people.ada.ask(go, {"proof": {"password": "a wrong one"}})
        assert refused.status_code == 403
    assert await _states(database, own) == ["running", "waiting", "waiting"]

    with live.changes(by=people.ids["Bo"]) as changes:
        gone = await people.ada.ask(go, body)
        assert gone.status_code in {200, 204}
        async with asyncio.timeout(5):
            assert (await changes.next()).thread_id in {UUID(own), UUID(second)}
    assert await _states(database, own) == ["stopped"] * 3
    assert await _states(database, second) == ["stopped"]
    assert await _states(database, others) == ["opened"]
    assert await _states(database, fees) == ["opened"]
    async with database.transaction() as data:
        first, *_ = await data.runs.of_thread(UUID(own))
        assert first.stopped_by_user is not None
        assert first.stopped_by_user.name == "Ada"
    # No worker gets the task that was stored for one of them.
    await tasks.publish()
    assert UUID(run["id"]) not in {one.run_id for one in published}


@GOES
async def test_an_agent_that_is_paused_in_such_a_chat_is_stopped(
    act: str, body: dict[str, Any], people: People, work: Work
) -> None:
    chat_id = await people.bo.begin("Heat pumps")
    (run,) = (await people.bo.read(f"/api/chats/{chat_id}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.pause()
    assert await family.state() == AgentState.PAUSED
    gone = await people.ada.ask(f"{act} /api/users/{people.ids['Bo']}", body)
    assert gone.status_code in {200, 204}
    assert await family.state() == AgentState.STOPPED
    assert await family.new_tasks() == set()


@GOES
async def test_a_shared_chat_goes_out_of_sight_with_its_owner(
    act: str, body: dict[str, Any], people: People, chat: dict[str, Any], live: Live
) -> None:
    cy, share = people.cy, "PUT /api/chats/{chat_id}/members/{user_id}"
    ids = {"chat_id": chat["chat_id"], "user_id": people.ids["Cy"]}
    assert (await people.bo.ask(share, {"access": "write"}, **ids)).is_success
    path, user = f"/api/chats/{chat['chat_id']}", f"/api/users/{people.ids['Bo']}"
    assert (await cy.read(path))["access"] == "write"
    with live.connection_of(people.ids["Cy"]) as joins_again:
        assert (await people.ada.ask(f"{act} {user}", body)).is_success
        assert joins_again.is_set()
    for one, sent in OF_A_CHAT.items():
        nothing = told(await cy.ask(one, sent, **nowhere()))
        assert nothing[0] == 404, one
        assert told(await cy.ask(one, sent, **chat)) == nothing, one
    if act == "DELETE":
        return
    # Once the owner is back, those with an access see the chat again.
    with live.changes(by=people.ids["Cy"]) as changes:
        on = {"switched_off": False, "proof": PROOF}
        assert (await people.ada.ask(f"PATCH {user}", on)).is_success
        async with asyncio.timeout(5):
            change = Change("thread", thread_id=UUID(chat["chat_id"]))
            assert await changes.next() == change
    again = await cy.read(path)
    assert again["access"] == "write"
    assert [one["state"] for one in again["runs"]] == ["stopped"]


@GOES
async def test_what_a_user_began_in_the_chat_of_another_goes_on(
    act: str,
    body: dict[str, Any],
    people: People,
    chat: dict[str, Any],
    database: Database,
) -> None:
    """The owner of the chat is still there, as the one of a project is."""
    share, cy = "PUT /api/chats/{chat_id}/members/{user_id}", people.ids["Cy"]
    ids = {"chat_id": chat["chat_id"], "user_id": cy}
    assert (await people.bo.ask(share, {"access": "write"}, **ids)).is_success
    line = "POST /api/chats/{chat_id}/runs"
    assert (await people.cy.ask(line, {"text": "And gas?"}, **ids)).is_success
    assert (await people.ada.ask(f"{act} /api/users/{cy}", body)).is_success
    assert await _states(database, chat["chat_id"]) == ["running", "waiting"]
    _, theirs = (await people.bo.read(f"/api/chats/{chat['chat_id']}"))["runs"]
    name = None if act == "DELETE" else "Cy"
    assert theirs["entered_by_user"] == {"id": str(cy), "name": name}


@pytest.mark.parametrize("removed", [True, False])
async def test_a_text_that_comes_as_its_user_goes_is_not_entered(
    removed: bool,
    people: People,
    chat: dict[str, Any],
    chats: Chats,
    database: Database,
) -> None:
    bo = people.ids["Bo"]
    async with asyncio.timeout(10), database.transaction() as data:
        await data.users.lock_one(bo)
        entering = [
            asyncio.create_task(chats.begin("One more", by=bo)),
            asyncio.create_task(chats.write(UUID(chat["chat_id"]), "Two", by=bo)),
        ]
        await asyncio.sleep(0.2)
        assert not any(one.done() for one in entering)
        await end_all(data, bo)
        if removed:
            await data.users.remove(bo)
        else:
            await data.users.switch(bo, active=False)
    for one in entering:
        with pytest.raises(UserGoneError):
            await one
    assert await _states(database, chat["chat_id"]) == ["running"]


@GOES
async def test_a_user_goes_after_the_text_that_came_before(
    act: str, body: dict[str, Any], people: People, database: Database
) -> None:
    go = f"{act} /api/users/{people.ids['Bo']}"
    async with asyncio.timeout(10), database.transaction() as data:
        assert await data.users.hold(people.ids["Bo"])
        going = asyncio.create_task(people.ada.ask(go, body))
        done, _ = await asyncio.wait([going], timeout=1)
        assert not done
    assert (await going).status_code in {200, 204}


async def test_who_was_just_removed_is_told_that_nobody_is_signed_in(
    people: People, chat: dict[str, Any], chats: Chats, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def gone(*given: Any, **named: Any) -> None:
        raise UserGoneError

    monkeypatch.setattr(chats, "begin", gone)
    monkeypatch.setattr(chats, "write", gone)
    text = {"text": "Two"}
    for path in ("POST /api/chats", f"POST /api/chats/{chat['chat_id']}/runs"):
        assert (await people.bo.ask(path, text)).status_code == 401

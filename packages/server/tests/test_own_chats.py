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
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.signs import Signs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.users import end_all
from benethos_officina_server.shared.memory import NewPoint
from benethos_officina_server.shared.runs import StoredCall
from benethos_officina_server.web.app import MOST_IN_A_REQUEST
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.who_may import THINGS
from given_browsers import PASSWORD, first_sign_in

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
COOKIE = "officina_session"
PROOF = {"password": PASSWORD}
WHY = {"reason": "So."}

# What is sent to each path about a chat or something of one. A new path fails the
# test below until it stands here.
OF_A_CHAT: dict[str, Any] = {
    "GET /api/chats/{chat_id}": None,
    "PATCH /api/chats/{chat_id}": {"title": "Pumps"},
    "POST /api/chats/{chat_id}/runs": {"text": "Two"},
    "GET /api/chats/{chat_id}/members": None,
    "PUT /api/chats/{chat_id}/members/{user_id}": {"access": "read"},
    "DELETE /api/chats/{chat_id}/members/{user_id}": None,
    "GET /api/runs/{run_id}": None,
    "GET /api/runs/{run_id}/agents": None,
    "GET /api/runs/{run_id}/events": None,
    "GET /api/runs/{run_id}/points": None,
    "GET /api/files/{file_id}/content": None,
    "DELETE /api/files/{file_id}": None,
    "POST /api/agents/{agent_id}/messages": {"text": "Hurry."},
    "POST /api/agents/{agent_id}/verdict": {
        "step": 1,
        "call_id": "run",
        "verdict": "allow",
    },
    "POST /api/agents/{agent_id}/answer": {"answer": "Because."},
    "POST /api/agents/{agent_id}/compaction": {},
    "DELETE /api/agents/{agent_id}/compaction": None,
    "POST /api/agents/{agent_id}/go-on": None,
    "POST /api/runs/{run_id}/take-out": None,
    "POST /api/runs/{run_id}/stop": None,
    "POST /api/chats/{chat_id}/move": {"new_project": {"name": "pumps"}},
}
# Every path of the server that names something by its id. A live connection has a
# test of its own.
AT_AN_ID = [
    act
    for act in PATHS
    if any(f"{{{name}}}" in act for name in THINGS) and not act.startswith("LIVE")
]
# What the owner is told of a file that went along already.
WENT_ALONG = "DELETE /api/files/{file_id}"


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
    file_id = await people.bo.send("plan.csv")
    chat_id = await people.bo.begin("Heat pumps", file_id)
    (run,) = (await people.bo.read(f"/api/chats/{chat_id}"))["runs"]
    family = await work(UUID(run["id"]))
    async with database.transaction() as data:
        await data.calls.add(
            StoredCall(
                agent_id=family.root,
                step=1,
                call_id="run",
                child_id=None,
                outcome=None,
                result=None,
                command="make",
                reason="Not sure.",
            )
        )
    await family.ask(family.root)
    await family.wait("ask", "run")
    return {
        "chat_id": chat_id,
        # It is stored as a thread. For a request it is none, and no project.
        "thread_id": chat_id,
        "project_id": chat_id,
        "run_id": run["id"],
        "agent_id": family.root,
        "file_id": file_id,
        # What else some paths name.
        "name": "plan.csv",
        "removed_id": uuid4(),
        "user_id": uuid4(),
    }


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


def _nowhere() -> dict[str, Any]:
    """Return ids that nothing has."""
    ids: dict[str, Any] = {name: uuid4() for name in THINGS}
    rest = {"name": "plan.csv", "removed_id": uuid4(), "user_id": uuid4()}
    return ids | rest | {"number": 10**12}


def _told(answer: Response) -> tuple[int, str]:
    return answer.status_code, answer.text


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
        nothing = _told(await people.cy.ask(act, **_nowhere()))
        assert nothing[0] == 404, act
        for other in (people.ada, people.cy):
            for body in (OF_A_CHAT.get(act), {"wrong": 1}):
                assert _told(await other.ask(act, body, **ids)) == nothing, act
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

    nowhere = await people.cy.ask("GET /api/chats/{chat_id}", **_nowhere())
    for content, told in (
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
                assert _told(answer) == _told(nowhere), content[:20]
        assert read == []
        answer = await people.bo.browser.post(
            path, content=sending(content), headers=as_json
        )
        assert (answer.status_code, len(read)) == (told, 1), content[:20]
        read.clear()


async def test_a_point_of_an_agent_of_a_chat_is_for_its_user(
    people: People, number: int
) -> None:
    for owner in (people.bo, people.program):
        assert (await owner.read(f"/api/points/{number}"))["text"] == "A pump is loud."


async def test_no_answer_holds_the_id_of_the_one_who_alone_sees_it(
    people: People, chat: dict[str, Any]
) -> None:
    for act in ("GET /api/chats/{chat_id}", "GET /api/runs/{run_id}"):
        assert "private_to" not in (await people.bo.ask(act, **chat)).text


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
    nowhere = await people.cy.browser.get("/api/chats", params={"after": str(uuid4())})
    assert _told(after) == _told(nowhere)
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
            assert all("private_to" not in one for one in news)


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
            assert (await changes.next()).private_to == people.ids["Bo"]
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

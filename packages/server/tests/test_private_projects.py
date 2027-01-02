"""A private project is for its owner, and for the users to whom the owner gave access.

For everybody else it does not exist, also for an administrator. The tests ask the whole
server, with every path to something of a project.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.states import PointLevel
from benethos_officina_common.users import Access, Role
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.shared.memory import NewPoint
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.who_may import THINGS

pytestmark = pytest.mark.projects("private")

# Every path that names something of a project by its id. What a person may do comes in
# the order of the rights, so nothing is changed before it was read.
OF_A_PROJECT = sorted(
    (
        act
        for act in PATHS
        if any(f"{{{name}}}" in act for name in THINGS.keys() - {"chat_id"})
        and not act.startswith("LIVE")
    ),
    key=lambda act: PATHS[act].right.value,
)
LETS_DO = {
    "reader": {Right.READ},
    "writer": {Right.READ, Right.OPERATE},
    "owner": {Right.READ, Right.OPERATE, Right.OWN},
}
# It is for a file that no text took yet.
OF_A_WAITING_FILE = "DELETE /api/files/{file_id}"


@pytest.fixture
async def project(api: AsyncClient, database: Database, work: Any) -> dict[str, Any]:
    """The ids of a project of the user of the test, with an agent that waits."""

    async def made(path: str, **body: Any) -> dict[str, Any]:
        answer = await api.post(path, json=body)
        assert answer.status_code == 201, answer.text
        return dict(answer.json())

    project_id = (await made("/api/projects", name="parking"))["id"]
    path = f"/api/projects/{project_id}"
    for name in ("plan.csv", "gone.csv"):
        saved = await api.post(f"{path}/files/{name}", content=b"1;2")
        assert saved.status_code == 201, saved.text
    assert (await api.delete(f"{path}/files/gone.csv")).status_code == 204
    (removed,) = (await api.get(f"{path}/removed-files")).json()["files"]
    thread = await made(f"{path}/threads", title="Fees")
    sent = (await api.post("/api/files/fees.csv", content=b"3;4")).json()["id"]
    task = {"task": "Find the fees.", "attachments": [sent]}
    run = await made(f"/api/threads/{thread['id']}/runs", **task)
    family = await work(UUID(run["id"]))
    await family.ask(family.root)
    await family.wait("ask")
    async with database.transaction() as data:
        number = await data.points.add(
            NewPoint(
                level=PointLevel.PROJECT,
                project_id=UUID(project_id),
                kind=PointKind.FACT,
                text="The fees are high.",
            )
        )
    return {
        "project_id": project_id,
        "thread_id": thread["id"],
        "run_id": run["id"],
        "agent_id": family.root,
        "number": number,
        "file_id": sent,
        # What else some paths name.
        "name": "plan.csv",
        "removed_id": removed["id"],
        "user_id": uuid4(),
    }


@pytest.fixture
async def people(
    api: AsyncClient, project: dict[str, Any], somebody: Any, give_access: Any
) -> dict[str, AsyncClient]:
    """The pages of the owner and of others, by what each has at the project."""
    pages = {"owner": api}
    for name, access in (("reader", Access.READ), ("writer", Access.WRITE)):
        one = await somebody(name)
        await give_access(UUID(project["project_id"]), one.id, access)
        pages[name] = one.api
    pages["stranger"] = (await somebody("stranger")).api
    pages["administrator"] = (await somebody("administrator", Role.ADMINISTRATOR)).api
    return pages


async def _ask(
    page: AsyncClient, act: str, ids: dict[str, Any], body: Any = None
) -> Response:
    method, path = act.split()
    return await page.request(method, path.format(**ids), json=body)


def _nowhere() -> dict[str, Any]:
    """Return ids that nothing has."""
    ids: dict[str, Any] = {name: uuid4() for name in THINGS}
    rest = {"name": "plan.csv", "removed_id": uuid4(), "user_id": uuid4()}
    return ids | rest | {"number": 10**12}


def _told(answer: Response) -> tuple[int, str]:
    return answer.status_code, answer.text


async def _whole(page: AsyncClient, ids: dict[str, Any]) -> list[Any]:
    """Return what a project holds."""
    path = f"/api/projects/{ids['project_id']}"
    parts = ("", "/changes", "/files", "/removed-files", "/threads", "/points")
    parts += ("/members",)
    answers = [await page.get(path + part) for part in parts]
    answers += [await page.get(f"/api/runs/{ids['run_id']}/events")]
    assert all(one.status_code == 200 for one in answers)
    return [one.json() for one in answers]


@pytest.mark.parametrize("who", ["stranger", "administrator"])
async def test_a_project_does_not_exist_for_somebody_without_access(
    who: str, people: dict[str, AsyncClient], project: dict[str, Any]
) -> None:
    before = await _whole(people["owner"], project)
    for act in OF_A_PROJECT:
        nothing = _told(await _ask(people[who], act, _nowhere()))
        assert nothing[0] == 404, act
        for body in (None, {"wrong": 1}):
            answer = await _ask(people[who], act, project, body)
            assert _told(answer) == nothing, act
    assert await _whole(people["owner"], project) == before


@pytest.mark.parametrize("who", LETS_DO)
async def test_somebody_with_access_may_do_what_it_is_for(
    who: str, people: dict[str, AsyncClient], project: dict[str, Any]
) -> None:
    before = await _whole(people["owner"], project)
    for act in OF_A_PROJECT:
        nothing = _told(await _ask(people[who], act, _nowhere()))
        answers = [
            await _ask(people[who], act, project, body) for body in ({"wrong": 1}, None)
        ]
        for answer in answers:
            # That the project is there is no secret to who reads it.
            is_unknown = _told(answer) == nothing
            assert is_unknown == (act == OF_A_WAITING_FILE and who == "owner"), act
            is_allowed = PATHS[act].right in LETS_DO[who]
            assert (answer.status_code != 403) == is_allowed, (act, answer.text)
    if who == "reader":
        assert await _whole(people["owner"], project) == before


async def _sent_of(page: AsyncClient, project_id: str) -> list[tuple[str, bool]]:
    """Return what each answer with a project says of the access of the one who asks."""
    path = f"/api/projects/{project_id}"
    one = await page.get(path)
    if one.status_code == 404:
        return []
    every = (await page.get("/api/projects")).json()
    listed = (await page.get("/api/overview/projects")).json()["projects"]
    found = [one.json(), *(each for each in every + listed if each["id"] == project_id)]
    assert len(found) == 3
    return [(each["access"], each["shared"]) for each in found]


async def test_a_project_says_what_the_one_who_asks_has_there(
    people: dict[str, AsyncClient], project: dict[str, Any]
) -> None:
    found = {
        who: await _sent_of(page, project["project_id"]) for who, page in people.items()
    }
    assert found == {
        "owner": [("owner", True)] * 3,
        "writer": [("write", True)] * 3,
        "reader": [("read", True)] * 3,
        "stranger": [],
        "administrator": [],
    }
    alone = (await people["reader"].post("/api/projects", json={"name": "own"})).json()
    assert (alone["access"], alone["shared"]) == ("owner", False)


async def test_who_hands_a_project_over_can_still_write_in_it(
    people: dict[str, AsyncClient], project: dict[str, Any], somebody: Any
) -> None:
    cy = await somebody("Cy")
    path = f"/api/projects/{project['project_id']}"
    before = people["owner"]
    given = await before.put(f"{path}/owner", json={"user_id": str(cy.id)})
    assert given.status_code == 200, given.text
    told = given.json()
    assert (told["owner"]["name"], told["access"], told["shared"]) == (
        "Cy",
        "write",
        True,
    )
    assert (await before.get(path)).json() == told
    change = "PATCH /api/projects/{project_id}"
    assert (await _ask(before, change, project)).status_code == 403
    assert (await _ask(before, "POST /api/runs/{run_id}/stop", project)).is_success
    # It is the next owner who has every right now.
    assert (await cy.api.get(path)).json()["access"] == "owner"
    assert (await cy.api.patch(path, json={"description": "Cars."})).is_success
    for who, status in (("reader", 200), ("writer", 200), ("administrator", 404)):
        assert (await people[who].get(path)).status_code == status


@pytest.mark.projects("open")
async def test_while_projects_are_open_everybody_counts_as_the_owner(
    people: dict[str, AsyncClient], project: dict[str, Any]
) -> None:
    for who, page in people.items():
        found = await _sent_of(page, project["project_id"])
        assert found == [("owner", True)] * 3, who
    # Each of them changes it, and it stays with its owner.
    path = f"/api/projects/{project['project_id']}"
    change = {"description": "Counts cars."}
    changed = await people["stranger"].patch(path, json=change)
    assert changed.json()["description"] == "Counts cars."
    assert changed.json()["owner"]["name"] == "Pat"


async def test_an_access_that_ends_while_a_project_is_read_hides_it(
    project: dict[str, Any],
    reader: Any,
    database: Database,
    projects: Projects,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The right was asked before. What is sent says what is so at the end."""
    look = projects.one

    async def one(project_id: UUID) -> Any:
        await _end_access(database, project, reader.id)
        return await look(project_id)

    monkeypatch.setattr(projects, "one", one)
    path = f"/api/projects/{project['project_id']}"
    assert _told(await reader.api.get(path)) == _told(
        await reader.api.get(f"/api/projects/{uuid4()}")
    )


def _follow(address: str, path: str, person: Any) -> connect:
    headers = {"Cookie": person.headers["Cookie"]}
    return connect(address + path, additional_headers=headers)


async def _end_of(connection: ClientConnection) -> int:
    """Wait until the server closes a connection, and return its code."""
    with pytest.raises(ConnectionClosed) as end:
        async with asyncio.timeout(5):
            while True:
                await connection.recv()
    assert end.value.rcvd is not None
    return end.value.rcvd.code


async def _next_change(connection: ClientConnection) -> dict[str, Any]:
    async with asyncio.timeout(5):
        return dict(json.loads(await connection.recv()))


@pytest.fixture
async def reader(
    project: dict[str, Any], somebody: Any, give_access: Any
) -> AsyncIterator[Any]:
    one = await somebody("Bo")
    await give_access(UUID(project["project_id"]), one.id, Access.READ)
    yield one


async def _end_access(database: Database, project: dict[str, Any], user: UUID) -> None:
    async with database.transaction() as data:
        assert await data.project_members.end(UUID(project["project_id"]), user)


async def test_a_run_is_followed_by_those_who_read_its_project(
    address: str, project: dict[str, Any], reader: Any, signed_in: Any, somebody: Any
) -> None:
    path = f"/api/live/runs/{project['run_id']}"
    for person in (signed_in, reader):
        async with _follow(address, path, person) as connection:
            assert (await _next_change(connection))["run_id"] == project["run_id"]
    stranger = await somebody("Cy")
    for run_id in (project["run_id"], uuid4()):
        path = f"/api/live/runs/{run_id}"
        async with _follow(address, path, stranger) as connection:
            assert await _end_of(connection) == 4404


async def test_the_connections_of_a_user_end_when_an_access_ends(
    address: str,
    project: dict[str, Any],
    reader: Any,
    signed_in: Any,
    database: Database,
    live: Live,
) -> None:
    lists, run = "/api/live/changes", f"/api/live/runs/{project['run_id']}"
    change = Change("project", project_id=UUID(project["project_id"]))
    async with (
        _follow(address, lists, signed_in) as of_owner,
        _follow(address, run, signed_in) as run_of_owner,
        _follow(address, lists, reader) as of_reader,
        _follow(address, run, reader) as run_of_reader,
    ):
        live.put(change)
        for connection in (of_owner, of_reader):
            assert (await _next_change(connection))["what"] == "project"
        # The first event says that the server looked at the run already.
        for connection in (run_of_owner, run_of_reader):
            assert (await _next_change(connection))["run_id"] == project["run_id"]
        await _end_access(database, project, reader.id)
        live.end_connections_of(reader.id)
        # The page joins again after a code below 4000.
        assert await _end_of(of_reader) == 1000
        assert await _end_of(run_of_reader) == 1000
        # Nobody else notices.
        live.put(change)
        assert (await _next_change(of_owner))["what"] == "project"
        answered = await run_of_owner.ping()
        async with asyncio.timeout(5):
            await answered
    # Then the run is not there, and the lists say nothing of the project.
    async with (
        _follow(address, run, reader) as run_of_reader,
        _follow(address, lists, reader) as of_reader,
    ):
        assert await _end_of(run_of_reader) == 4404
        live.put(change)
        own = (await reader.api.post("/api/chats", json={"text": "Boilers"})).json()
        assert (await _next_change(of_reader))["thread_id"] == own["id"]


async def test_an_access_that_ends_while_a_page_joins_is_noticed(
    address: str,
    project: dict[str, Any],
    reader: Any,
    database: Database,
    live: Live,
    stored_runs: StoredRuns,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The right is asked before the connection is counted, and once more after it."""
    look = stored_runs.run

    async def end_access() -> None:
        await _end_access(database, project, reader.id)
        live.end_connections_of(reader.id)

    async def too_late(run_id: UUID, *, by: UUID) -> Any:
        await end_access()
        return await look(run_id, by=by)

    async def too_early(run_id: UUID, *, by: UUID) -> Any:
        found = await look(run_id, by=by)
        await end_access()
        return found

    path = f"/api/live/runs/{project['run_id']}"
    for run, code in ((too_early, 1000), (too_late, 4404)):
        monkeypatch.setattr(stored_runs, "run", run)
        async with _follow(address, path, reader) as connection:
            assert await _end_of(connection) == code
        async with database.transaction() as data:
            await data.project_members.give(
                UUID(project["project_id"]), reader.id, Access.READ
            )

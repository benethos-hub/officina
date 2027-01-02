"""No list over several projects holds a project that the user does not read.

Most tests let a condition in ``data/storage/project_access.py`` leave one of two
projects out. What is there of that project is then in no list and no count. The user
then finds no place of it either, as it is without an access, so the live news say
nothing of it. The last tests are about the two conditions themselves, and about the
users whom they let through.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient, Response
from sqlalchemy import Select, select

from benethos_officina_common.messaging.event_data import SkillLoadEndedData
from benethos_officina_common.messaging.events import SkillLoadEnded
from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.states import PointLevel, PointState
from benethos_officina_common.users import Access, Role
from benethos_officina_server.data.storage import project_access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.places import PlaceTable
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Change, Changes, Live
from benethos_officina_server.domain.runs.signs import Signs
from benethos_officina_server.domain.skills import Skill, Skills
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.workers import Workers
from benethos_officina_server.shared.memory import NewPoint
from benethos_officina_server.shared.places import Thing
from benethos_officina_server.web.paths import PATHS

Work = Callable[[UUID], Awaitable[Any]]
LeaveOut = Callable[..., None]

# The two conditions.
READS = "readable_projects"
OPERATES = "operable_projects"


@dataclass(frozen=True)
class Asks:
    """Which condition a query asks, and what is sent with it."""

    condition: str
    params: dict[str, str] = field(default_factory=dict)


# Everything that goes over several projects. A new list is entered here, and the test
# then wants to see both projects in it.
QUERIES: dict[str, Asks] = {
    "GET /api/projects": Asks(READS),
    "GET /api/overview/projects": Asks(READS),
    "GET /api/search": Asks(READS, {"text": "tide"}),
    "GET /api/runs": Asks(READS),
    "GET /api/waiting": Asks(OPERATES),
    "GET /api/waiting/lines": Asks(OPERATES),
    "GET /api/waiting/results": Asks(OPERATES),
    "GET /api/waiting/pauses": Asks(OPERATES),
    "GET /api/waiting/points": Asks(OPERATES),
    "GET /api/state": Asks(READS),
    "GET /api/skills": Asks(READS),
    "LIVE /api/live/changes": Asks(READS),
    "POST /api/agents/go-on": Asks(OPERATES),
}
LISTS = [one for one in QUERIES if one.startswith("GET ")]
# What is read without the id of anything and names no project. Chats belong to none.
NAMES_NO_PROJECT = {
    "GET /api/chats",
    "GET /api/config",
    "GET /api/me",
    "GET /api/openapi.json",
    "GET /api/me/second-factor",
    "GET /api/me/sessions",
    "GET /api/me/sign-ins",
    "GET /api/me/tokens",
    "GET /api/session",
    "GET /api/settings",
    "GET /api/sign-ins",
    "GET /api/users",
    "GET /api/users/active",
}
# The lists that take the id of a project as a filter.
FILTERED = (
    "/api/runs",
    "/api/waiting",
    "/api/waiting/lines",
    "/api/waiting/results",
    "/api/waiting/pauses",
    "/api/waiting/points",
)


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The types of the tests, and one skill that can be loaded."""
    skill = Skill(name="letter", description="Writes a letter.", instructions="Write.")
    return Catalog(
        catalog.types, catalog.workflows, catalog.checks, skills=Skills([skill], {})
    )


def _every_other(project_id: UUID) -> Callable[[UUID], Select[tuple[UUID]]]:
    """Return a condition that leaves one project out, for any user."""

    def every_other(by: UUID) -> Select[tuple[UUID]]:
        return select(projects.c.id).where(projects.c.id != project_id)

    return every_other


@pytest.fixture
def leave_out(monkeypatch: pytest.MonkeyPatch) -> LeaveOut:
    """Let one condition, the reading one without a name, leave a project out.

    Who does not read a project finds nothing of it by an id either.
    """
    look, hidden = PlaceTable.of, set[UUID | None]()

    async def of(self: PlaceTable, thing: Thing, id_: Any, *, by: UUID) -> Any:
        place = await look(self, thing, id_, by=by)
        return None if place and place.project_id in hidden else place

    monkeypatch.setattr(PlaceTable, "of", of)

    def out(project_id: UUID, condition: str = READS) -> None:
        monkeypatch.setattr(project_access, condition, _every_other(project_id))
        if condition == READS:
            hidden.add(project_id)

    return out


@pytest.fixture
def workers_heard(workers: Workers, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the server know that every worker had the time to send a sign."""
    clock = time.monotonic
    monkeypatch.setattr(
        "benethos_officina_server.domain.workers.time.monotonic",
        lambda: clock() + 100,
    )


@dataclass
class Filled:
    """A project with something in every list, and what names it."""

    id: UUID
    name: str
    thread_ids: list[UUID] = field(default_factory=list)
    run_ids: list[UUID] = field(default_factory=list)
    agent_ids: list[UUID] = field(default_factory=list)
    paused: Any = None
    # An agent whose turn goes on.
    busy: Any = None

    def names(self) -> list[str]:
        ids = [self.id, *self.thread_ids, *self.run_ids, *self.agent_ids]
        return [self.name, *map(str, ids)]


Fill = Callable[[str], Awaitable[Filled]]


@pytest.fixture
def fill(
    database: Database,
    tables: str,
    projects: Projects,
    threads: Threads,
    work: Work,
    events: Events,
) -> Fill:
    async def enter(found: Filled, title: str, *tasks: str) -> UUID:
        thread = await threads.open(found.id, f"{found.name} tide {title}", None)
        found.thread_ids.append(thread.id)
        for task in tasks:
            run_id = await threads.enter(thread.id, f"{found.name} {task}", "engineer")
            found.run_ids.append(run_id)
        return thread.id

    async def begin(found: Filled) -> Any:
        family = await work(found.run_ids[-1])
        found.agent_ids.append(family.root)
        return family

    async def load_skill(family: Any) -> None:
        frame = family._frame(family.root)
        data = SkillLoadEndedData(
            call_id="a", skill="letter", loaded=True, missing=None
        )
        await events.take(SkillLoadEnded(**frame, data=data))

    async def filled(name: str) -> Filled:
        project = await projects.enter(
            name,
            makes_repository=True,
            description="tide",
            skills=("gone",),
            # Every thread below works at the same time.
            threads_at_work=8,
        )
        found = Filled(project.id, name)
        # A question waits.
        await enter(found, "asks", "ask")
        asking = await begin(found)
        await asking.ask(asking.root, f"{name} which one?")
        await asking.wait("ask")
        await enter(found, "works", "work")
        found.busy = await begin(found)
        # An agent is paused until a person adds money. It loaded a skill before.
        await enter(found, "pays", "pay")
        found.paused = await begin(found)
        await load_skill(found.paused)
        await found.paused.pause(reason="money")
        # A run failed, and another one is held behind it.
        failing = await enter(found, "fails", "fail")
        family = await begin(found)
        run_id = await threads.enter(failing, f"{name} behind", "engineer")
        found.run_ids.append(run_id)
        await family.fail(family.root)
        # A result that was checked waits, and a point for the memory.
        checked = await enter(found, "checked")
        with psycopg.connect(tables) as connection:
            connection.execute(
                "UPDATE threads SET checked_at = now(), checked_in_run_id = %s"
                " WHERE id = %s",
                (found.run_ids[0], checked),
            )
        async with database.transaction() as data:
            number = await data.points.add(
                NewPoint(
                    level=PointLevel.PROJECT,
                    project_id=found.id,
                    kind=PointKind.FACT,
                    text=f"{name} tide is high.",
                    state=PointState.OFFERED,
                )
            )
            await data.points.give([number], to_person=True)
        return found

    return filled


async def _read(api: AsyncClient, path: str, **params: str) -> Response:
    return await api.get(path, params=params)


async def _text_of(api: AsyncClient, route: str) -> str:
    path = route.removeprefix("GET ")
    answer = await _read(api, path, **QUERIES[route].params)
    assert answer.status_code == 200, answer.text
    return answer.text


def _in(text: str, found: Filled) -> list[str]:
    return [one for one in found.names() if one in text]


def test_each_list_without_an_id_is_named() -> None:
    read = {one for one in PATHS if one.startswith("GET ") and "{" not in one}
    assert read == set(LISTS) | NAMES_NO_PROJECT, "enter the new path above"


@pytest.mark.parametrize("condition", [READS, OPERATES])
@pytest.mark.usefixtures("workers_heard")
async def test_a_list_holds_no_project_that_its_condition_leaves_out(
    condition: str, api: AsyncClient, fill: Fill, leave_out: LeaveOut
) -> None:
    kept, out = await fill("parking"), await fill("harbor")
    for route in LISTS:
        before = await _text_of(api, route)
        # The list covers both, so that it can be seen to leave one out.
        assert _in(before, kept) and _in(before, out), route
    leave_out(out.id, condition)
    for route in LISTS:
        after = await _text_of(api, route)
        assert _in(after, kept), route
        # The other condition takes nothing from it.
        is_out = QUERIES[route].condition == condition
        assert (_in(after, out) == []) == is_out, route


async def test_the_counts_beside_the_projects_leave_one_out(
    api: AsyncClient, fill: Fill, leave_out: LeaveOut
) -> None:
    await fill("parking")
    out = await fill("harbor")

    async def counts() -> dict[str, int]:
        found = await _read(api, "/api/overview/projects")
        return dict(found.json()["by_state"])

    before = await counts()
    leave_out(out.id)
    after = await counts()
    assert (before["every"], before["needs_person"]) == (2, 2)
    assert (after["every"], after["needs_person"]) == (1, 1)


async def test_what_waits_is_counted_where_the_user_decides_on_it(
    api: AsyncClient, fill: Fill, leave_out: LeaveOut
) -> None:
    await fill("parking")
    out = await fill("harbor")

    async def rows() -> tuple[dict[str, Any], dict[str, int]]:
        found = (await _read(api, "/api/overview/projects")).json()
        return {one["name"]: one for one in found["projects"]}, found["by_state"]

    async def waiting() -> tuple[list[str], int, int]:
        path = f"/api/projects/{out.id}/threads/page"
        listed = (await _read(api, path, state="waiting")).json()
        counts = listed["by_state"]
        return (
            [one["standing"] for one in listed["threads"]],
            counts["waiting"],
            counts["every"],
        )

    before, counted = await rows()
    numbers = [one for one in before["harbor"] if one.endswith("_waiting")]
    assert len(numbers) == 7
    assert before["harbor"]["standing"] == "needs_person"
    assert (counted["every"], counted["needs_person"]) == (2, 2)
    standings = ["to_confirm", "held", "asks", "asks"]
    assert await waiting() == (standings, 4, 5)
    # Somebody else decides there. So nothing waits for the user.
    leave_out(out.id, OPERATES)
    after, counted = await rows()
    assert [after["harbor"][one] for one in numbers] == [0] * 7
    assert after["harbor"]["standing"] == "working"
    assert after["parking"] == before["parking"]
    assert (counted["every"], counted["needs_person"]) == (2, 1)
    assert await waiting() == ([], 0, 5)
    # A thread still says how it stands.
    path = f"/api/projects/{out.id}/threads/page"
    page = (await _read(api, path)).json()
    assert {one["standing"] for one in page["threads"]} == {*standings, "working"}


async def test_an_id_outside_of_a_path_finds_nothing_that_is_left_out(
    api: AsyncClient, fill: Fill, leave_out: LeaveOut
) -> None:
    kept, out = await fill("parking"), await fill("harbor")
    for path in FILTERED:
        assert (await _read(api, path, project=str(out.id))).json() != [], path
    behind = str(out.run_ids[0])
    assert (await _read(api, "/api/runs", after=behind)).status_code == 200
    leave_out(out.id)
    leave_out(out.id, OPERATES)
    for path in FILTERED:
        assert (await _read(api, path, project=str(out.id))).json() == [], path
    # As for an id that nobody has.
    unknown = await _read(api, "/api/runs", after=str(uuid4()))
    refused = await _read(api, "/api/runs", after=behind)
    assert (refused.status_code, refused.json()) == (
        unknown.status_code,
        unknown.json(),
    )
    assert (await _read(api, "/api/runs", after=str(kept.run_ids[0]))).is_success


async def test_a_text_takes_no_file_of_a_project_that_is_left_out(
    api: AsyncClient, fill: Fill, threads: Threads, leave_out: LeaveOut
) -> None:
    kept, out = await fill("parking"), await fill("harbor")
    sent = await api.post("/api/files/harbor.csv", content=b"1;2")
    file_id = sent.json()["id"]
    theirs = await threads.open(out.id, "harbor files", None)
    body = {"task": "Look.", "attachments": [file_id]}
    entered = await api.post(f"/api/threads/{theirs.id}/runs", json=body)
    assert entered.status_code == 201, entered.text
    leave_out(out.id)
    own = f"/api/threads/{kept.thread_ids[0]}/runs"

    async def along(one: object) -> tuple[int, str]:
        answer = await api.post(own, json={"task": "Look.", "attachments": [str(one)]})
        return answer.status_code, answer.text.replace(str(one), "the file")

    assert await along(file_id) == await along(uuid4())


async def test_only_pauses_that_may_be_ended_one_by_one_end_together(
    api: AsyncClient, fill: Fill, leave_out: LeaveOut
) -> None:
    kept, out = await fill("parking"), await fill("harbor")
    leave_out(out.id, OPERATES)
    answer = await api.post("/api/agents/go-on", json={"reason": "money"})
    assert answer.status_code == 204, answer.text
    assert await kept.paused.state() != "paused"
    assert await out.paused.state() == "paused"


async def _told(changes: Changes) -> list[Change | RequestSign]:
    """Take what a listener gets until nothing more comes."""
    found: list[Change | RequestSign] = []
    try:
        while True:
            async with asyncio.timeout(0.5):
                found.append(await changes.next())
    except TimeoutError:
        return found


def _sign(found: Filled) -> RequestSign:
    family = found.busy
    return RequestSign(
        run_id=family.run_id,
        agent_id=family.root,
        turn=1,
        phase="thinks",
        seconds=2,
        tokens=9,
    )


@pytest.mark.parametrize(
    ("conditions", "heard"),
    [
        # Who does not read a project does not decide in it either.
        ((READS, OPERATES), set()),
        ((OPERATES,), {"run", "thread", "project", "memory", "sign"}),
    ],
    ids=["a stranger", "a reader"],
)
async def test_the_live_news_say_nothing_of_a_project_that_is_left_out(
    conditions: tuple[str, ...],
    heard: set[str],
    database: Database,
    live: Live,
    fill: Fill,
    threads: Threads,
    work: Work,
    leave_out: LeaveOut,
    user_id: UUID,
) -> None:
    kept, out = await fill("parking"), await fill("harbor")
    for condition in conditions:
        leave_out(out.id, condition)
    signs = Signs(database, live)

    async def news_of(found: Filled) -> set[str]:
        """Change what every list shows, let a request run, and say what is told."""
        await signs.take(_sign(found))
        thread = await threads.open(found.id, f"{found.name} tide new", None)
        found.thread_ids.append(thread.id)
        run_id = await threads.enter(thread.id, f"{found.name} more", "engineer")
        found.run_ids.append(run_id)
        family = await work(run_id)
        await family.ask(family.root, f"{found.name} what now?")
        await family.wait("ask")
        live.put(Change("project", project_id=found.id))
        live.put(Change("memory", project_id=found.id))
        told = await _told(changes)
        (other,) = {kept.id, out.id} - {found.id}
        assert str(other) not in str(told)
        return {one.what if isinstance(one, Change) else "sign" for one in told}

    with live.changes(by=user_id) as changes:
        await changes.begin()
        assert await news_of(out) == heard
        everything = {"run", "thread", "project", "memory", "sign", "waiting"}
        assert await news_of(kept) == everything


async def test_a_page_that_is_opened_later_gets_no_sign_of_what_is_left_out(
    database: Database, live: Live, fill: Fill, leave_out: LeaveOut, user_id: UUID
) -> None:
    kept, out = await fill("parking"), await fill("harbor")
    signs = Signs(database, live)
    for found in (kept, out):
        await signs.take(_sign(found))
    leave_out(out.id)
    with live.changes(by=user_id) as changes:
        await changes.begin()
        told = await _told(changes)
    assert [one.run_id for one in told if isinstance(one, RequestSign)] == [
        kept.busy.run_id
    ]


async def _names(database: Database, condition: str, by: UUID) -> set[str]:
    """Return the names of the projects that a condition lets through for a user."""
    ids = getattr(project_access, condition)(by)
    async with database.transaction() as data:
        found = await data.projects._connection.scalars(
            select(projects.c.name).where(projects.c.id.in_(ids))
        )
        return set(found)


@pytest.fixture
async def given(
    database: Database, projects: Projects, another_user_id: UUID, give_access: Any
) -> None:
    """Two projects of the user of the test are shared with another one, and one not.

    The other user has a project too.
    """
    for name, access in (
        ("read", Access.READ),
        ("written", Access.WRITE),
        ("kept", None),
    ):
        project = await projects.enter(name)
        if access is not None:
            await give_access(project.id, another_user_id, access)
    await projects.enter("theirs", by=another_user_id)


@pytest.mark.projects("private")
@pytest.mark.usefixtures("given")
async def test_a_user_has_the_own_projects_and_those_that_were_shared(
    database: Database, user_id: UUID, another_user_id: UUID
) -> None:
    own = {"read", "written", "kept"}
    for by, reads, operates in (
        # An administrator, who has no more than others.
        (user_id, own, own),
        (another_user_id, {"theirs", "read", "written"}, {"theirs", "written"}),
        (uuid4(), set(), set()),
    ):
        assert await _names(database, READS, by) == reads
        assert await _names(database, OPERATES, by) == operates


@pytest.mark.projects("private")
@pytest.mark.usefixtures("workers_heard")
async def test_each_list_is_for_who_has_the_right_in_the_project(
    api: AsyncClient, fill: Fill, somebody: Any, give_access: Any
) -> None:
    found = await fill("parking")
    reader, writer = await somebody("Reader"), await somebody("Writer")
    await give_access(found.id, reader.id, Access.READ)
    await give_access(found.id, writer.id, Access.WRITE)
    # An administrator sees no project of others either.
    stranger = await somebody("Stranger")
    administrator = await somebody("Administrator", Role.ADMINISTRATOR)
    for route in LISTS:
        reads = QUERIES[route].condition == READS
        for page, is_there in (
            (api, True),
            (writer.api, True),
            (reader.api, reads),
            (stranger.api, False),
            (administrator.api, False),
        ):
            there = _in(await _text_of(page, route), found)
            assert bool(there) == is_there, (route, there)


@pytest.mark.projects("open")
@pytest.mark.usefixtures("given")
async def test_while_projects_are_open_every_user_has_them_all(
    database: Database, user_id: UUID
) -> None:
    for by in (user_id, uuid4()):
        for condition in (READS, OPERATES):
            assert len(await _names(database, condition, by)) == 4

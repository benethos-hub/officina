"""A chat that its owner shares is there for the users who have access to it."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_server.data.storage.database import Database
from given_people import Person, people_at

pytestmark = pytest.mark.nobody_signed_in
END = "DELETE /api/chats/{chat_id}/members/{user_id}"
MOVE = "POST /api/chats/{chat_id}/move"
# Gives a user an access to a project.
MEMBER = "PUT /api/projects/{project_id}/members/{user_id}"
Work = Callable[[UUID], Awaitable[Any]]
# When the day of the readers began.
DAY = datetime.fromisoformat("2026-12-28T00:00:00+00:00")


@pytest.fixture
async def people(
    api: AsyncClient, database: Database, tables: str, let_in: Callable[..., Any]
) -> AsyncIterator[list[Person]]:
    """Ada, who manages the users, and Bo, Cy and Di, who do not."""
    async with people_at(api, tables, let_in, "Ada", "Bo", "Cy", "Di") as people:
        yield people


async def _list(person: Person, whose: str | None = None, **query: Any) -> Any:
    if whose is not None:
        query["whose"] = whose
    return await person.read("/api/chats", day_began=DAY.isoformat(), **query)


def _ids(page: Any) -> list[UUID]:
    return [UUID(one["id"]) for one in page["chats"]]


async def test_the_list_holds_the_own_chats_or_those_of_others(
    people: list[Person], written: Callable[..., None]
) -> None:
    ada, bo, cy, di = people
    own, shared = await cy.begin("Boilers"), await bo.begin("Heat pumps")
    await bo.begin("Nobody else reads this")
    written(shared, DAY)
    for access in ("read", "write"):
        assert (await bo.share(shared, cy, access)).status_code == 200
        for whose in (None, "own"):
            page = await _list(cy, whose)
            assert _ids(page) == [own]
            assert page["chats"][0]["opened_by_user"] == cy.user
            assert page["by_age"]["every"] == 1
            assert page["by_whose"] == {"own": 1, "shared": 1}
        page = await _list(cy, "shared")
        (one,) = page["chats"]
        assert datetime.fromisoformat(one.pop("last_text_at")) == DAY
        assert one == {
            "id": str(shared),
            "title": "Heat pumps",
            "opened_by_user": bo.user,
        }
        assert page["by_age"]["every"] == 1
        assert page["by_whose"] == {"own": 1, "shared": 1}
    # Nobody else has it among the chats of others, its owner neither.
    for other, count in ((ada, 0), (bo, 2), (di, 0)):
        page = await _list(other, "shared")
        assert (page["chats"], page["by_age"]["every"]) == ([], 0)
        assert page["by_whose"] == {"own": count, "shared": 0}
    assert (await cy.browser.get("/api/chats?whose=every")).status_code == 422


async def test_the_filters_hold_for_the_chats_of_others(
    people: list[Person], written: Callable[..., None]
) -> None:
    _, bo, cy, di = people
    times = {"Pump of today": 0, "Pump of the week": 3, "Old pump": 9, "Gas": 9}
    chats = {}
    for title, days in times.items():
        # Cy and Di have such chats too. Those of Bo alone are shared.
        for owner in (cy, di, bo):
            chats[title] = await owner.begin(title)
            written(chats[title], DAY - timedelta(days=days))
        assert (await bo.share(chats[title], cy, "read")).status_code == 200

    async def shown(**query: str) -> list[UUID]:
        return _ids(await _list(cy, "shared", **query))

    today, week, old, gas = chats.values()
    assert await shown(age="today") == [today]
    assert await shown(age="week") == [today, week]
    assert await shown(age="older") == sorted([old, gas])
    assert await shown(title="pump") == [today, week, old]
    assert await shown(title="pump", age="older") == [old]
    page = await _list(cy, "shared", title="pump", age="older")
    assert page["by_age"] == {"every": 3, "today": 1, "week": 2, "older": 1}
    # The title counts for both sides, and the age for none of the two.
    assert page["by_whose"] == {"own": 3, "shared": 3}
    assert (await _list(cy, title="gas"))["by_whose"] == {"own": 1, "shared": 1}


async def test_the_chats_of_others_come_in_pages(
    people: list[Person], written: Callable[..., None]
) -> None:
    _, bo, cy, di = people
    chats = [await bo.begin("Heat pumps") for _ in range(3)]
    for days, chat in enumerate(chats):
        written(chat, DAY - timedelta(days=days))
        assert (await bo.share(chat, cy, "read")).status_code == 200
    first = await _list(cy, "shared", most=1)
    assert (_ids(first), first["older"]) == ([chats[0]], True)
    rest = await _list(cy, "shared", after=chats[0])
    assert (_ids(rest), rest["older"]) == (chats[1:], False)
    # An own chat is a place in this list too.
    own = await cy.begin("Boilers")
    written(own, DAY - timedelta(days=1, hours=12))
    assert _ids(await _list(cy, "shared", after=own)) == [chats[2]]

    async def refused(person: Person, after: UUID) -> tuple[int, str]:
        query = {"whose": "shared", "after": str(after)}
        answer = await person.browser.get("/api/chats", params=query)
        return answer.status_code, answer.text

    nowhere = await refused(cy, uuid4())
    assert nowhere[0] == 404
    # A chat without access is none, also when the access ended.
    assert await refused(di, chats[0]) == nowhere
    assert await refused(cy, await di.begin("Boilers")) == nowhere
    ended = await bo.ask(END, chat_id=chats[0], user_id=cy.id)
    assert ended.status_code == 204
    assert await refused(cy, chats[0]) == nowhere
    assert _ids(await _list(cy, "shared")) == chats[1:]


async def test_a_chat_of_others_that_moved_is_in_no_list_of_chats(
    people: list[Person], work: Work
) -> None:
    _, bo, cy, _ = people
    shared = await bo.begin("Heat pumps")
    assert (await bo.share(shared, cy, "write")).status_code == 200
    assert _ids(await _list(cy, "shared")) == [shared]
    (run,) = (await bo.read(f"/api/chats/{shared}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.finish(family.root, "Done.")
    moved = await bo.ask(MOVE, {"new_project": {"name": "pumps"}}, chat_id=shared)
    assert moved.is_success, moved.text
    page = await _list(cy, "shared")
    assert (page["chats"], page["by_age"]["every"]) == ([], 0)
    assert page["by_whose"] == {"own": 0, "shared": 0}
    # For its owner it stays a place in the list. For Cy it is none.
    for person, status in ((bo, 200), (cy, 404)):
        after = await person.browser.get("/api/chats", params={"after": str(shared)})
        assert after.status_code == status


@pytest.mark.projects("private")
async def test_a_shared_chat_goes_into_a_project_of_another_user(
    people: list[Person], work: Work, database: Database
) -> None:
    _, bo, cy, di = people
    shared = await bo.begin("Heat pumps")
    assert (await bo.share(shared, cy, "write")).status_code == 200
    (run,) = (await bo.read(f"/api/chats/{shared}"))["runs"]
    family = await work(UUID(run["id"]))
    await family.finish(family.root, "Done.")
    made = await di.ask("POST /api/projects", {"name": "pumps"})
    project = made.json()["id"]

    async def let_in(person: Person, access: str) -> None:
        body, ids = {"access": access}, {"project_id": project, "user_id": person.id}
        given = await di.ask(MEMBER, body, **ids)
        assert given.status_code == 200, given.text

    async def answers(person: Person, thread: UUID, run: object) -> list[Any]:
        paths = f"/api/chats/{thread}", f"/api/threads/{thread}", f"/api/runs/{run}"
        got = [await person.browser.get(path) for path in paths]
        return [(one.status_code, one.text) for one in got]

    await let_in(bo, "write")
    moved = await bo.ask(MOVE, {"project_id": project}, chat_id=shared)
    assert moved.status_code == 200, moved.text
    async with database.transaction() as data:
        assert await data.chat_members.of(shared) == []
    # The access to the chat was to write, and nothing of it is left.
    assert await answers(cy, shared, run["id"]) == await answers(cy, uuid4(), uuid4())
    await let_in(cy, "read")
    for person in (bo, cy, di):
        chat, thread, of_run = await answers(person, shared, run["id"])
        assert (chat[0], thread, of_run[0]) == (404, (200, moved.text), 200)
    more = "POST /api/threads/{thread_id}/runs"
    refused = await cy.ask(more, {"task": "Go on."}, thread_id=shared)
    assert refused.status_code == 403, refused.text


async def test_the_chats_of_an_owner_who_is_switched_off_are_in_no_list(
    people: list[Person], database: Database
) -> None:
    _, bo, cy, _ = people
    shared, own = await bo.begin("Heat pumps"), await cy.begin("Boilers")
    assert (await bo.share(shared, cy, "write")).status_code == 200

    async def look() -> tuple[list[UUID], int, int]:
        page = await _list(cy, "shared")
        return _ids(page), page["by_age"]["every"], page["by_whose"]["shared"]

    for active in (False, True):
        async with database.transaction() as data:
            await data.users.switch(bo.id, active=active)
        assert await look() == (([shared], 1, 1) if active else ([], 0, 0))
        after = await cy.browser.get("/api/chats", params={"after": str(shared)})
        assert after.status_code == (200 if active else 404)
    async with database.transaction() as data:
        await data.users.remove(bo.id)
    assert await look() == ([], 0, 0)
    assert _ids(await _list(cy)) == [own]

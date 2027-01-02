"""The pages of those with an access learn what happens in a chat, and to the access.

Each test lets Bo begin a chat and share it. The user of the test is an administrator.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any
from uuid import UUID, uuid4

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats, ProjectForChat
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.runs.live import Change, Changes, Live
from benethos_officina_server.domain.runs.signs import Signs

Work = Callable[[UUID], Awaitable[Any]]
AGAIN = 1000


@pytest.fixture
def chat_members(database: Database, live: Live) -> ChatMembers:
    return ChatMembers(database, live)


@pytest.fixture
async def bo(somebody: Any) -> Any:
    return await somebody("Bo")


@pytest.fixture
async def cy(somebody: Any) -> Any:
    return await somebody("Cy")


@pytest.fixture
async def chat(chats: Chats, bo: Any) -> UUID:
    return (await chats.begin("Heat pumps", by=bo.id)).id


async def _told(changes: Changes) -> list[Change | RequestSign]:
    """Take what a listener gets until nothing more comes."""
    found: list[Change | RequestSign] = []
    with suppress(TimeoutError):
        while True:
            async with asyncio.timeout(0.3):
                found.append(await changes.next())
    return found


async def test_an_access_that_changes_is_told_to_who_reads_the_chat(
    chat: UUID,
    bo: Any,
    cy: Any,
    user_id: UUID,
    chat_members: ChatMembers,
    live: Live,
) -> None:
    told = [Change("thread", thread_id=chat)]

    async def give(access: Access) -> None:
        await chat_members.give(chat, cy.id, access, by=bo.id)

    async def end(user: UUID) -> bool:
        """End an access, and say whether the connections of its user end."""
        with live.connection_of(user) as joins_again:
            await chat_members.end(chat, user, by=bo.id)
            return joins_again.is_set()

    with (
        live.changes(by=bo.id) as of_owner,
        live.changes(by=cy.id) as of_cy,
        live.changes(by=user_id) as of_administrator,
    ):
        for access in (Access.READ, Access.WRITE, Access.READ):
            await give(access)
            assert (await _told(of_owner), await _told(of_cy)) == (told, told), access
            # It is there already, so nothing changes.
            await give(access)
            assert (await _told(of_owner), await _told(of_cy)) == ([], []), access
        # A user without an access has none that could end.
        assert not await end(user_id)
        assert (await _told(of_owner), await _told(of_cy)) == ([], [])
        # Who lost it is told nothing. The connections of that user end instead.
        assert await end(cy.id)
        assert (await _told(of_owner), await _told(of_cy)) == (told, [])
        assert not await end(cy.id)
        assert (await _told(of_owner), await _told(of_cy)) == ([], [])
        assert await _told(of_administrator) == []


@pytest.mark.usefixtures("sign_clock")
@pytest.mark.parametrize("access", Access)
async def test_who_has_access_gets_the_news_of_a_chat(
    access: Access,
    chat: UUID,
    bo: Any,
    cy: Any,
    user_id: UUID,
    chats: Chats,
    chat_members: ChatMembers,
    database: Database,
    live: Live,
    work: Work,
) -> None:
    await chat_members.give(chat, cy.id, access, by=bo.id)
    # Cy has an own chat too, of which nobody else hears.
    own = (await chats.begin("Boilers", by=cy.id)).id
    with (
        live.changes(by=cy.id) as changes,
        live.changes(by=bo.id) as of_owner,
        live.changes(by=user_id) as of_administrator,
    ):
        for one in (changes, of_owner, of_administrator):
            await one.begin()
        (run,) = await chats.runs(chat, by=bo.id)
        family = await work(run.id)
        sign = RequestSign(
            run_id=family.run_id,
            agent_id=family.root,
            turn=1,
            phase="thinks",
            seconds=2,
            tokens=9,
        )
        await Signs(database, live).take(sign)
        await family.ask(family.root)
        await family.wait("ask")
        await chats.rename(chat, "Pumps", by=bo.id)
        await chats.rename(own, "Gas", by=cy.id)
        # What waits is for who can answer.
        waits = [] if access == Access.READ else [Change("waiting")]
        about = [Change("run", run.id, chat), Change("thread", thread_id=chat)]
        own_change = Change("thread", thread_id=own)
        assert await _told(changes) == [sign, *about, own_change, *waits]
        assert await _told(of_owner) == [sign, *about, Change("waiting")]
        assert await _told(of_administrator) == []
    # A page that is opened later gets the sign too, if its user reads the chat.
    for user, signs in ((cy.id, [sign]), (bo.id, [sign]), (user_id, [])):
        with live.changes(by=user) as later:
            await later.begin()
            assert await _told(later) == signs


def _follow(address: str, path: str, person: Any) -> connect:
    headers = {"Cookie": person.headers["Cookie"]}
    return connect(address + path, additional_headers=headers)


async def _end_of(connection: Any) -> int:
    """Wait until the server closes a connection, and return its code."""
    with pytest.raises(ConnectionClosed) as end:
        async with asyncio.timeout(5):
            while True:
                await connection.recv()
    assert end.value.rcvd is not None
    return end.value.rcvd.code


async def test_the_pages_of_a_user_join_again_when_an_access_ends(
    address: str,
    chat: UUID,
    bo: Any,
    cy: Any,
    chats: Chats,
    chat_members: ChatMembers,
    live: Live,
) -> None:
    await chat_members.give(chat, cy.id, Access.READ, by=bo.id)
    (run,) = await chats.runs(chat, by=bo.id)
    lists, of_run = "/api/live/changes", f"/api/live/runs/{run.id}"
    async with (
        _follow(address, of_run, bo) as run_of_bo,
        _follow(address, of_run, cy) as run_of_cy,
        _follow(address, lists, bo) as lists_of_bo,
        _follow(address, lists, cy) as lists_of_cy,
    ):
        # The first message says that the server looked at the run already.
        for connection in (run_of_bo, run_of_cy):
            async with asyncio.timeout(5):
                assert json.loads(await connection.recv())["kind"] == "agent_changed"
        await chat_members.end(chat, cy.id, by=bo.id)
        for connection in (run_of_cy, lists_of_cy):
            assert await _end_of(connection) == AGAIN
        # Nobody else notices.
        async with asyncio.timeout(5):
            told = json.loads(await lists_of_bo.recv())
            assert (told["what"], told["thread_id"]) == ("thread", str(chat))
            await (await run_of_bo.ping())
    # Then the run is none, as one that is not there.
    for run_id in (run.id, uuid4()):
        async with _follow(address, f"/api/live/runs/{run_id}", cy) as connection:
            assert await _end_of(connection) == 4404


async def test_a_chat_that_moves_is_out_of_sight_for_who_had_access(
    chat: UUID,
    bo: Any,
    cy: Any,
    somebody: Any,
    chats: Chats,
    chat_members: ChatMembers,
    database: Database,
    live: Live,
    work: Work,
) -> None:
    di = await somebody("Di")
    for user, access in ((cy.id, Access.WRITE), (di.id, Access.READ)):
        await chat_members.give(chat, user, access, by=bo.id)
    other = (await chats.begin("Boilers", by=bo.id)).id
    await chat_members.give(other, di.id, Access.READ, by=bo.id)
    (run,) = await chats.runs(chat, by=bo.id)
    family = await work(run.id)
    await family.finish(family.root, "Loud.")
    with (
        live.connection_of(bo.id) as of_bo,
        live.connection_of(cy.id) as of_cy,
        live.connection_of(di.id) as of_di,
    ):
        moved = await chats.move(chat, ProjectForChat("pumps"), by=bo.id)
        assert [one.is_set() for one in (of_bo, of_cy, of_di)] == [False, True, True]
    async with database.transaction() as data:
        assert await data.chat_members.of(chat) == []
        # The access to another chat stays.
        assert [one.user_id for one in await data.chat_members.of(other)] == [di.id]
    path = f"/api/projects/{moved.project_id}/members"
    assert (await bo.api.get(path)).json()["members"] == []


@pytest.mark.projects("private")
async def test_an_access_to_a_chat_opens_no_project_that_it_moves_into(
    chat: UUID,
    bo: Any,
    cy: Any,
    chats: Chats,
    chat_members: ChatMembers,
    give_access: Any,
    live: Live,
    work: Work,
) -> None:
    await chat_members.give(chat, cy.id, Access.WRITE, by=bo.id)
    (run,) = await chats.runs(chat, by=bo.id)
    family = await work(run.id)
    await family.finish(family.root, "Loud.")
    moved = await chats.move(chat, ProjectForChat("pumps"), by=bo.id)
    paths = (f"/api/threads/{chat}", f"/api/runs/{run.id}", f"/api/chats/{chat}")
    assert [(await cy.api.get(one)).status_code for one in paths] == [404] * 3
    with live.changes(by=cy.id) as changes:
        live.put(Change("thread", thread_id=chat, project_id=moved.project_id))
        live.put(Change("project", project_id=moved.project_id))
        # One from before the move can still come.
        live.put(Change("thread", thread_id=chat))
        assert await _told(changes) == []
    # An access to the project opens it there.
    await give_access(moved.project_id, cy.id, Access.READ)
    assert [(await cy.api.get(one)).status_code for one in paths] == [200, 200, 404]

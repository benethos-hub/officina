"""The owner of a chat gives other users access to it, changes it and ends it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response

from benethos_officina_common.states import ThreadKind
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import UnknownChatError
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.errors import AccessRefusedError
from given_browsers import another_browser

pytestmark = pytest.mark.nobody_signed_in
NO_SUCH_USER = "There is no such user, or the user is switched off."
GIVE = "PUT /api/chats/{chat_id}/members/{user_id}"
END = "DELETE /api/chats/{chat_id}/members/{user_id}"
LIST = "GET /api/chats/{chat_id}/members"


class Person:
    """A user with a browser."""

    def __init__(self, browser: AsyncClient, signed_in: Any) -> None:
        self._browser = browser
        self.id: UUID = signed_in.user_id
        self.user: dict[str, str] = signed_in.user

    async def ask(self, act: str, body: Any = None, **ids: Any) -> Response:
        method, path = act.split()
        return await self._browser.request(method, path.format(**ids), json=body)


@dataclass(frozen=True)
class Talk:
    """A chat of Bo, and the requests about who has access to it."""

    id: UUID
    bo: Person

    async def give(self, to: UUID, access: str, by: Person | None = None) -> Response:
        ids = {"chat_id": self.id, "user_id": to}
        return await (by or self.bo).ask(GIVE, {"access": access}, **ids)

    async def end(self, user_id: UUID, by: Person | None = None) -> Response:
        return await (by or self.bo).ask(END, chat_id=self.id, user_id=user_id)

    async def members(self) -> Any:
        answer = await self.bo.ask(LIST, chat_id=self.id)
        assert answer.status_code == 200, answer.text
        return answer.json()["members"]


@pytest.fixture
async def people(
    api: AsyncClient, database: Database, tables: str, let_in: Callable[..., Any]
) -> AsyncIterator[list[Person]]:
    """Ada, who manages the users, and Bo, Cy and Di, who do not."""
    people, browsers = [], []
    for name in ("Ada", "Bo", "Cy", "Di"):
        role = "administrator" if name == "Ada" else "user"
        signed_in = let_in(tables, name=name, role=role)
        browsers.append(another_browser(api))
        browsers[-1].headers.update(signed_in.headers)
        people.append(Person(browsers[-1], signed_in))
    yield people
    for one in browsers:
        await one.aclose()


@pytest.fixture
async def talk(people: list[Person]) -> Talk:
    _, bo, *_ = people
    begun = await bo.ask("POST /api/chats", {"text": "Heat pumps"})
    assert begun.status_code == 201, begun.text
    return Talk(UUID(begun.json()["id"]), bo)


@pytest.fixture
def chat_members(database: Database) -> ChatMembers:
    return ChatMembers(database)


async def test_the_owner_gives_access_changes_it_and_ends_it(
    people: list[Person], talk: Talk, chat_members: ChatMembers
) -> None:
    *_, cy, di = people
    assert await talk.members() == []
    of_di = (await talk.give(di.id, "write")).json()
    given = await talk.give(cy.id, "read")
    assert given.status_code == 200, given.text
    of_cy = given.json()
    assert of_cy == {"user": cy.user, "access": "read", "shared_at": of_cy["shared_at"]}
    assert await talk.members() == [of_cy, of_di]
    stored = await chat_members.of(talk.id, by=talk.bo.id)
    times = [datetime.fromisoformat(one["shared_at"]) for one in (of_cy, of_di)]
    assert times == [one.shared_at for one in stored]
    # It is the same access from then on, so its time stays.
    of_cy["access"], of_di["access"] = "write", "read"
    for one in (of_cy, of_di):
        changed = await talk.give(UUID(one["user"]["id"]), one["access"])
        assert (changed.status_code, changed.json()) == (200, one)
    assert await talk.members() == [of_cy, of_di]
    ended = await talk.end(cy.id)
    assert (ended.status_code, ended.content) == (204, b"")
    assert await talk.members() == [of_di]


async def test_an_access_opens_no_chat_yet(people: list[Person], talk: Talk) -> None:
    *_, cy, di = people
    nothing = {"detail": "There is no chat with this id."}
    for access in Access:
        assert (await talk.give(cy.id, access)).status_code == 200
        for act in ("GET /api/chats/{chat_id}", LIST):
            answer = await cy.ask(act, chat_id=talk.id)
            assert (answer.status_code, answer.json()) == (404, nothing)
        for refused in (await talk.give(di.id, "read", cy), await talk.end(cy.id, cy)):
            assert (refused.status_code, refused.json()) == (404, nothing)
    assert (await cy.ask("GET /api/chats")).json()["chats"] == []
    assert [one["access"] for one in await talk.members()] == ["write"]


async def test_who_cannot_get_access_is_refused_with_the_reason(
    people: list[Person], talk: Talk
) -> None:
    ada, bo, cy, _ = people
    assert (await talk.give(cy.id, "write")).status_code == 200
    off = await ada.ask(f"PATCH /api/users/{cy.id}", {"switched_off": True})
    assert off.status_code == 200, off.text
    for to, why in (
        (uuid4(), NO_SUCH_USER),
        (cy.id, NO_SUCH_USER),
        (bo.id, "The chat belongs to this user."),
    ):
        refused = await talk.give(to, "read")
        assert (refused.status_code, refused.json()) == (409, {"detail": why})
    # The access of a user who is switched off stays as it was, until the owner ends it.
    (left,) = await talk.members()
    assert (left["user"], left["access"]) == (cy.user, "write")
    assert (await talk.end(cy.id)).status_code == 204
    assert await talk.members() == []


@pytest.mark.parametrize(
    "body", [{}, {"access": "own"}, {"access": None}, {"access": "read", "until": 1}]
)
async def test_an_access_is_one_of_two_words(
    body: dict[str, Any], people: list[Person], talk: Talk
) -> None:
    *_, di = people
    refused = await talk.bo.ask(GIVE, body, chat_id=talk.id, user_id=di.id)
    assert refused.status_code == 422
    assert await talk.members() == []


async def test_the_end_of_an_access_that_nobody_has_changes_nothing(
    people: list[Person], talk: Talk
) -> None:
    _, bo, cy, di = people
    await talk.give(di.id, "read")
    before = await talk.members()
    for user_id in (cy.id, bo.id, uuid4()):
        ended = await talk.end(user_id)
        assert (ended.status_code, ended.content) == (204, b"")
    assert await talk.members() == before


async def test_everybody_with_access_reads_who_else_has_it(
    people: list[Person], talk: Talk, chat_members: ChatMembers
) -> None:
    ada, bo, cy, di = people
    await talk.give(cy.id, "read")
    await talk.give(di.id, "write")
    for one in (bo, cy, di):
        found = await chat_members.of(talk.id, by=one.id)
        assert [(one.user_id, one.access) for one in found] == [
            (cy.id, Access.READ),
            (di.id, Access.WRITE),
        ]
    await talk.end(cy.id)
    for other in (ada, cy):
        with pytest.raises(UnknownChatError):
            await chat_members.of(talk.id, by=other.id)
    with pytest.raises(UnknownChatError):
        await chat_members.of(uuid4(), by=bo.id)


async def test_the_owner_alone_changes_who_has_access(
    people: list[Person], talk: Talk, chat_members: ChatMembers
) -> None:
    ada, _, cy, di = people
    await talk.give(cy.id, "write")
    before = await talk.members()
    for other in (ada, cy, di):
        with pytest.raises(UnknownChatError):
            await chat_members.give(talk.id, di.id, Access.READ, by=other.id)
        with pytest.raises(UnknownChatError):
            await chat_members.end(talk.id, cy.id, by=other.id)
    assert await talk.members() == before


@pytest.mark.parametrize("gone", ["removed", "switched off"])
async def test_a_user_who_goes_at_that_moment_gets_no_access(
    gone: str,
    people: list[Person],
    talk: Talk,
    chat_members: ChatMembers,
    database: Database,
    until_waiting: Any,
) -> None:
    _, bo, cy, _ = people
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.users.lock_one(cy.id)
            giving = asyncio.create_task(
                chat_members.give(talk.id, cy.id, Access.READ, by=bo.id)
            )
            await until_waiting(1)
            if gone == "removed":
                await data.users.remove(cy.id)
            else:
                await data.users.switch(cy.id, active=False)
        with pytest.raises(AccessRefusedError, match="is switched off"):
            await giving
    assert await talk.members() == []


async def test_an_owner_who_is_switched_off_at_that_moment_blocks_nobody(
    people: list[Person],
    talk: Talk,
    chat_members: ChatMembers,
    database: Database,
    until_waiting: Any,
) -> None:
    """Both hold Ada and the chat of Bo. In another order they wait for good."""
    ada, bo, *_ = people
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.users.lock_one(bo.id)
            switching = asyncio.create_task(
                ada.ask(f"PATCH /api/users/{bo.id}", {"switched_off": True})
            )
            # It holds every administrator from here on, and waits for Bo.
            await until_waiting(1)
            giving = asyncio.create_task(
                chat_members.give(talk.id, ada.id, Access.READ, by=bo.id)
            )
            await until_waiting(2)
        assert (await switching).status_code == 200
        assert (await giving).user_id == ada.id


async def test_a_chat_that_moves_at_that_moment_gives_no_access(
    people: list[Person],
    talk: Talk,
    chat_members: ChatMembers,
    database: Database,
    until_waiting: Any,
) -> None:
    _, bo, cy, di = people
    await talk.give(cy.id, "read")
    made = await bo.ask("POST /api/projects", {"name": "pumps"})
    project_id = UUID(made.json()["id"])
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.chats.lock(talk.id)
            acts = [
                asyncio.create_task(act)
                for act in (
                    chat_members.give(talk.id, di.id, Access.READ, by=bo.id),
                    chat_members.end(talk.id, cy.id, by=bo.id),
                )
            ]
            await until_waiting(2)
            await data.chats.move(
                talk.id, project_id, "pumps", ThreadKind.WORK, after_run=1
            )
        for act in acts:
            with pytest.raises(UnknownChatError):
                await act

"""An owner gives other users access, and it is stored once for each of them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import MetaData, text
from sqlalchemy.exc import IntegrityError

from benethos_officina_common.users import Access, Role
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.data.storage.members import MemberTable, shared_with
from benethos_officina_server.data.storage.tables.members import chat_members


@dataclass(frozen=True)
class Given:
    """Two chats of one owner, and two users who have no access so far."""

    chat: UUID
    other_chat: UUID
    owner: UUID
    bo: UUID
    cy: UUID


@pytest.fixture
async def given(database: Database) -> Given:
    async with database.transaction() as data:
        owner, bo, cy = [await _user(data, name) for name in ("Ann", "Bo", "Cy")]
        chats = [await _chat(data, owner) for _ in range(2)]
    return Given(*chats, owner, bo, cy)


async def _user(data: Transaction, name: str, key: str | None = None) -> UUID:
    user = await data.users.add(
        uuid4(),
        name,
        key or name.lower(),
        "a hash",
        datetime.now(UTC),
        role=Role.USER,
    )
    assert user is not None
    return user.id


async def _chat(data: Transaction, owner: UUID) -> UUID:
    chat_id = uuid4()
    await data.chats.add(chat_id, "Heat pumps", "chat", owner)
    return chat_id


async def test_an_access_is_read_with_the_name_of_the_user(
    database: Database, given: Given
) -> None:
    async with database.transaction() as data:
        assert await data.chat_members.of(given.chat) == []
        await data.chat_members.give(given.chat, given.cy, Access.READ)
        await data.chat_members.give(given.chat, given.bo, Access.WRITE)
    async with database.transaction() as data:
        bo, cy = await data.chat_members.of(given.chat)
        assert (bo.user_id, bo.name, bo.access) == (given.bo, "Bo", Access.WRITE)
        assert (cy.user_id, cy.name, cy.access) == (given.cy, "Cy", Access.READ)
        # Each got access at a time of its own, also within one transaction.
        assert cy.shared_at < bo.shared_at
        assert await data.chat_members.one(given.chat, given.bo) == bo
        assert await data.chat_members.one(given.other_chat, given.bo) is None
        assert await data.chat_members.of(given.other_chat) == []


async def test_who_has_access_is_read_in_the_order_of_the_names(
    database: Database, given: Given
) -> None:
    """The form that is compared gives the order, as in the list of the users."""
    async with database.transaction() as data:
        # Neither the names as they are written nor the times give the same order.
        for name, key in (("A", "3"), ("C", "1"), ("D", "4"), ("B", "2")):
            user = await _user(data, name, key)
            await data.chat_members.give(given.chat, user, Access.READ)
        members = await data.chat_members.of(given.chat)
    assert [one.name for one in members] == ["C", "B", "A", "D"]


async def test_another_access_takes_the_place_of_the_first(
    database: Database, given: Given
) -> None:
    wanted, seen = [Access.READ, Access.WRITE, Access.WRITE, Access.READ], []
    async with database.transaction() as data:
        other = await data.chat_members.give(given.chat, given.bo, Access.READ)
    for access in wanted:
        async with database.transaction() as data:
            returned = await data.chat_members.give(given.chat, given.cy, access)
        async with database.transaction() as data:
            assert await data.chat_members.of(given.chat) == [other, returned]
        seen.append(returned)
    assert [one.access for one in seen] == wanted
    # Since when somebody has access does not change with it.
    assert len({one.shared_at for one in seen}) == 1


async def test_an_access_ends_once_and_alone(database: Database, given: Given) -> None:
    async with database.transaction() as data:
        for chat in (given.chat, given.other_chat):
            await data.chat_members.give(chat, given.bo, Access.READ)
            await data.chat_members.give(chat, given.cy, Access.READ)
    async with database.transaction() as data:
        assert await data.chat_members.end(given.chat, given.bo)
        assert not await data.chat_members.end(given.chat, given.bo)
    async with database.transaction() as data:
        (left,) = await data.chat_members.of(given.chat)
        assert left.user_id == given.cy
        assert len(await data.chat_members.of(given.other_chat)) == 2


async def test_all_accesses_to_a_place_end_together(
    database: Database, given: Given
) -> None:
    bo, cy = given.bo, given.cy
    async with database.transaction() as data:
        for user, access in ((bo, Access.READ), (cy, Access.WRITE)):
            await data.chat_members.give(given.chat, user, access)
        await data.chat_members.give(given.other_chat, cy, Access.READ)
    async with database.transaction() as data:
        assert await data.chat_members.end_all(given.chat) == {bo, cy}
        assert await data.chat_members.end_all(given.chat) == set()
    async with database.transaction() as data:
        assert await data.chat_members.of(given.chat) == []
        (left,) = await data.chat_members.of(given.other_chat)
        assert left.user_id == cy


async def test_the_accesses_to_several_places_are_read_at_once(
    database: Database, given: Given
) -> None:
    async with database.transaction() as data:
        members = data.chat_members
        third = await _chat(data, given.owner)
        await members.give(given.chat, given.bo, Access.READ)
        await members.give(given.chat, given.cy, Access.WRITE)
        await members.give(given.other_chat, given.cy, Access.READ)
        await members.give(third, given.bo, Access.READ)
        found = await members.to_any([given.chat, given.other_chat])
        # Each comes once, in no order that somebody could rely on.
        assert sorted(found) == sorted(
            [
                (given.chat, given.bo),
                (given.chat, given.cy),
                (given.other_chat, given.cy),
            ]
        )
        assert await members.to_any([]) == []


async def test_the_access_goes_with_the_user_who_is_removed(
    database: Database, given: Given
) -> None:
    async with database.transaction() as data:
        await data.chat_members.give(given.chat, given.bo, Access.WRITE)
        await data.chat_members.give(given.chat, given.cy, Access.READ)
    async with database.transaction() as data:
        await data.users.remove(given.bo)
    async with database.transaction() as data:
        (left,) = await data.chat_members.of(given.chat)
        assert left.user_id == given.cy


async def test_an_owner_can_have_a_row_and_needs_none(
    database: Database, given: Given
) -> None:
    async with database.transaction() as data:
        assert await data.chat_members.one(given.chat, given.owner) is None
        await data.chat_members.give(given.chat, given.owner, Access.WRITE)
        (row,) = await data.chat_members.of(given.chat)
    assert (row.user_id, row.access) == (given.owner, Access.WRITE)


async def test_a_list_asks_to_what_a_user_was_given_access(
    database: Database, given: Given
) -> None:
    async with database.transaction() as data:
        await data.chat_members.give(given.chat, given.bo, Access.READ)
        await data.chat_members.give(given.other_chat, given.bo, Access.WRITE)
        await data.chat_members.give(given.chat, given.cy, Access.WRITE)
        found = [
            set(await data.chat_members._connection.scalars(query))
            for query in (
                shared_with(chat_members, given.bo),
                shared_with(chat_members, given.bo, to_write=True),
                shared_with(chat_members, given.owner),
            )
        ]
    assert found == [{given.chat, given.other_chat}, {given.other_chat}, set()]


@pytest.mark.parametrize("missing", ["user_id", "chat_id"])
async def test_an_access_needs_a_user_and_a_chat_that_are_there(
    missing: str, database: Database, given: Given
) -> None:
    ids = {"chat_id": given.chat, "user_id": given.bo} | {missing: uuid4()}
    with pytest.raises(IntegrityError, match=f"chat_members_{missing}_fkey"):
        async with database.transaction() as data:
            await data.chat_members.give(ids["chat_id"], ids["user_id"], Access.READ)


async def test_each_table_holds_the_accesses_to_places_of_its_kind(
    database: Database, given: Given
) -> None:
    """Another table of the same form has other accesses, also to the same id."""
    other = chat_members.to_metadata(MetaData(), name="other_members")
    make = "CREATE TEMPORARY TABLE other_members (LIKE chat_members INCLUDING ALL)"
    async with database.transaction() as data:
        connection = data.chat_members._connection
        await connection.execute(text(f"{make} ON COMMIT DROP"))
        others = MemberTable(connection, other)
        await data.chat_members.give(given.chat, given.cy, Access.READ)
        for access in (Access.READ, Access.WRITE):
            await others.give(given.chat, given.bo, access)
        (here,), (there,) = [
            await table.of(given.chat) for table in (data.chat_members, others)
        ]
        assert (here.user_id, here.access) == (given.cy, Access.READ)
        assert (there.user_id, there.access) == (given.bo, Access.WRITE)
        assert not await data.chat_members.end(given.chat, given.bo)
        assert await others.end(given.chat, given.bo)

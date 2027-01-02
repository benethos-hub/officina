"""Read and write the chats. A chat is a thread that belongs to no project."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any, Final
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Row,
    Subquery,
    and_,
    case,
    func,
    insert,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import (
    Author,
    ChatAge,
    ThreadKind,
    ThreadState,
    Whose,
)
from benethos_officina_server.data.storage.chat_access import open_to
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.threads import runs, threads
from benethos_officina_server.shared.chats import Chat, ListedChat, WantedChats

_CHATS = select(
    threads.c.id,
    threads.c.title,
    threads.c.opened_at,
    named(threads.c.opened_by_id, "opened_by_user"),
    threads.c.opened_by_id.label("private_to"),
).where(threads.c.kind == ThreadKind.CHAT)

# Today is the last one of them.
_WEEK: Final = timedelta(days=6)


class ChatTable:
    """The chats, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, chat_id: UUID, title: str, short: str, by: UUID) -> None:
        await self._connection.execute(
            insert(threads).values(
                id=chat_id,
                title=title,
                short=short,
                kind=ThreadKind.CHAT,
                opened_by=Author.PERSON,
                opened_by_id=by,
                state=ThreadState.OPEN,
                notice_runs=0,
            )
        )

    async def one(self, chat_id: UUID) -> Chat | None:
        rows = await self._connection.execute(_CHATS.where(threads.c.id == chat_id))
        return _chat(rows.one_or_none())

    async def is_place(self, chat_id: UUID, by: UUID) -> bool:
        """Say whether a chat is a place in the lists of a user.

        An own one still is when it moved into a project since.
        """
        own = and_(
            threads.c.opened_by_id == by,
            or_(threads.c.kind == ThreadKind.CHAT, threads.c.moved_at.is_not(None)),
        )
        of_others = and_(threads.c.kind == ThreadKind.CHAT, open_to(by))
        found = await self._connection.scalar(
            select(threads.c.id).where(threads.c.id == chat_id, or_(own, of_others))
        )
        return found is not None

    async def of_run(self, run_id: UUID) -> Chat | None:
        """Return the chat that a run belongs to, if it is one."""
        chat_id = await self._connection.scalar(
            select(runs.c.thread_id).where(runs.c.id == run_id)
        )
        return None if chat_id is None else await self.one(chat_id)

    async def lock(self, chat_id: UUID) -> Chat | None:
        """Return a chat and hold back other writers of its line until the end."""
        rows = await self._connection.execute(
            _CHATS.where(threads.c.id == chat_id).with_for_update(of=threads)
        )
        return _chat(rows.one_or_none())

    async def lock_of_user(self, user_id: UUID) -> list[UUID]:
        """Return the chats that a user began and hold back other writers of them."""
        rows = await self._connection.execute(
            select(threads.c.id)
            .where(threads.c.kind == ThreadKind.CHAT, threads.c.opened_by_id == user_id)
            .order_by(threads.c.id)
            .with_for_update()
        )
        return [row.id for row in rows]

    async def rename(self, chat_id: UUID, title: str) -> None:
        await self._connection.execute(
            update(threads).where(threads.c.id == chat_id).values(title=title)
        )

    async def move(
        self,
        chat_id: UUID,
        project_id: UUID,
        short: str,
        kind: ThreadKind,
        after_run: int,
    ) -> None:
        """Make a chat a thread of a project. Its id, title and runs stay."""
        await self._connection.execute(
            update(threads)
            .where(threads.c.id == chat_id)
            .values(
                project_id=project_id,
                short=short,
                kind=kind,
                moved_after_place=after_run,
                moved_at=func.clock_timestamp(),
            )
        )

    async def page(
        self, wanted: WantedChats, after: UUID | None, most: int
    ) -> list[ListedChat]:
        """Return at most so many chats, the one with the newest text first.

        With ``after`` they begin behind that chat, whether or not it is wanted.
        """
        every = _with_newest_text(wanted)
        query = (
            select(every)
            .where(_of_age(every, wanted, wanted.age))
            .order_by(every.c.last_text_at.desc(), every.c.id)
            .limit(most)
        )
        if after is not None:
            newest = _newest_text(after, _from_its_time_as_a_chat(after))
            time = select(newest).scalar_subquery()
            query = query.where(
                or_(
                    every.c.last_text_at < time,
                    and_(every.c.last_text_at == time, every.c.id > after),
                )
            )
        rows = await self._connection.execute(query)
        return [ListedChat(**_with_owner(row)) for row in rows]

    async def counts(self, wanted: WantedChats) -> dict[str, int]:
        """Count what each filter would show under the title that is given."""
        every = _with_newest_text(wanted)
        ages = [None, *ChatAge]
        row = (
            await self._connection.execute(
                select(
                    *(func.count().filter(_of_age(every, wanted, one)) for one in ages)
                ).select_from(every)
            )
        ).one()
        return {one or "every": count for one, count in zip(ages, row, strict=True)}

    async def counts_by_whose(self, wanted: WantedChats) -> dict[str, int]:
        """Count the own chats and those of others under the title that is given."""
        found = {}
        for whose in Whose:
            fits = _fits(replace(wanted, whose=whose))
            query = select(func.count()).select_from(threads).where(fits)
            found[whose.value] = await self._connection.scalar(query) or 0
        return found


def private_to() -> ColumnElement[UUID | None]:
    """Return the user who alone sees a thread. It has to be in the query.

    A chat has one. A thread of a project has none.
    """
    return case((threads.c.kind == ThreadKind.CHAT, threads.c.opened_by_id))


def seen_by(user_id: UUID | None) -> ColumnElement[bool]:
    """Leave out the chats that are private to another user.

    It says the same as ``may_see`` in ``domain/rights.py``, for a list.
    """
    return or_(private_to().is_(None), private_to() == user_id)


def _chat(row: Row[*tuple[Any, ...]] | None) -> Chat | None:
    return None if row is None else Chat(**_with_owner(row))


def _with_owner(row: Row[*tuple[Any, ...]]) -> dict[str, Any]:
    return {**row._mapping, "opened_by_user": user_in(row.opened_by_user)}


def _newest_text(
    chat_id: UUID | ColumnElement[UUID], *only: ColumnElement[bool]
) -> ColumnElement[object]:
    """Return when a person wrote into a chat last. A fold is no text of a person."""
    return (
        select(func.max(runs.c.opened_at))
        .where(runs.c.thread_id == chat_id, runs.c.entered_by == Author.PERSON, *only)
        .scalar_subquery()
    )


def _from_its_time_as_a_chat(chat_id: UUID) -> ColumnElement[bool]:
    """Leave out what was written into a thread since its chat moved into a project.

    Such a chat is still a place in the list of chats, where it stood before.
    """
    moved_after = select(threads.c.moved_after_place).where(threads.c.id == chat_id)
    return runs.c.place <= func.coalesce(moved_after.scalar_subquery(), runs.c.place)


def _with_newest_text(wanted: WantedChats) -> Subquery:
    query = select(
        threads.c.id,
        threads.c.title,
        named(threads.c.opened_by_id, "opened_by_user"),
        _newest_text(threads.c.id).label("last_text_at"),
    )
    return query.where(_fits(wanted)).subquery()


def _fits(wanted: WantedChats) -> ColumnElement[bool]:
    """Leave the chats of one side with a title, of every age."""
    own = threads.c.opened_by_id == wanted.by
    side = own if wanted.whose == Whose.OWN else open_to(wanted.by)
    found = and_(threads.c.kind == ThreadKind.CHAT, side)
    if wanted.title:
        titled = threads.c.title.icontains(wanted.title, autoescape=True)
        found = and_(found, titled)
    return found


def _of_age(
    every: Subquery, wanted: WantedChats, age: ChatAge | None
) -> ColumnElement[bool]:
    week = wanted.day_began - _WEEK
    match age:
        case None:
            return true()
        case ChatAge.TODAY:
            return every.c.last_text_at >= wanted.day_began
        case ChatAge.WEEK:
            return every.c.last_text_at >= week
        case ChatAge.OLDER:
            return every.c.last_text_at < week

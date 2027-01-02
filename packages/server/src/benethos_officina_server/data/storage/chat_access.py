"""Which chats of others a user can reach, said in SQL for a query over chats."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import ColumnElement, and_, select

from benethos_officina_server.data.storage.members import shared_with
from benethos_officina_server.data.storage.tables.members import chat_members
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.data.storage.tables.users import users


def open_to(by: UUID) -> ColumnElement[bool]:
    """Leave the chats of others to which a user has access.

    ``threads`` has to be in the query. A chat is out of sight for the others while its
    owner is switched off, and for good once the owner is removed.
    """
    return and_(
        threads.c.id.in_(shared_with(chat_members, by)),
        threads.c.opened_by_id.in_(select(users.c.id).where(users.c.active)),
    )

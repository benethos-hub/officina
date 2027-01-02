"""Which chats a user reads, and in which the user writes, said in SQL.

A chat is for the user who began it, and for those to whom that user gave an access.
While its owner is switched off it is out of sight for the others, and for good once the
owner is removed. That stands here alone. A query over threads or their runs asks one of
the two:

- ``seen_by`` leaves out the chats that the user does not read. That is ``Right.READ``
  of ``domain/rights.py``.
- ``writable_by`` leaves out those in which the user does not write. That is
  ``Right.OPERATE``, for a query whose rows the server then acts on for the user.

What belongs to a project passes both. ``project_access.py`` says who has access to it.
What the owner alone decides on is asked there with ``in_owned``, also for a chat.
``threads`` has to be in the query.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, or_, select

from benethos_officina_common.states import ThreadKind
from benethos_officina_server.data.storage.members import shared_with
from benethos_officina_server.data.storage.tables.members import chat_members
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.data.storage.tables.users import users


def seen_by(user_id: UUID | None) -> ColumnElement[bool]:
    """Leave out the chats that a user does not read, or all without a user."""
    return _without_others(user_id, to_write=False)


def writable_by(user_id: UUID | None) -> ColumnElement[bool]:
    """Leave out the chats in which a user does not write, or all without a user."""
    return _without_others(user_id, to_write=True)


def _without_others(user_id: UUID | None, *, to_write: bool) -> ColumnElement[bool]:
    in_project = threads.c.kind != ThreadKind.CHAT
    if user_id is None:
        return in_project
    own = threads.c.opened_by_id == user_id
    return or_(in_project, own, open_to(user_id, to_write=to_write))


def open_to(user_id: UUID, *, to_write: bool = False) -> ColumnElement[bool]:
    """Leave the chats of others to which a user has access alone.

    With ``to_write`` they are those in which the user can write.
    """
    return and_(
        threads.c.id.in_(shared_with(chat_members, user_id, to_write=to_write)),
        _is_active(threads.c.opened_by_id),
    )


def given_at(
    chat_id: ColumnElement[Any], owner_id: ColumnElement[Any], by: ColumnElement[Any]
) -> ColumnElement[str | None]:
    """Select what a user was given at one chat of another user, or nothing."""
    return (
        select(chat_members.c.access)
        .where(
            chat_members.c.place_id == chat_id,
            chat_members.c.user_id == by,
            _is_active(owner_id),
        )
        .correlate_except(chat_members)
        .scalar_subquery()
    )


def _is_active(owner_id: ColumnElement[Any]) -> ColumnElement[bool]:
    """Say whether the owner of a chat is there and switched on."""
    return owner_id.in_(select(users.c.id).where(users.c.active))

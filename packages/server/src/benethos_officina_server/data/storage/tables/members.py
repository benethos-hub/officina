"""The tables of the users to whom an owner gave access."""

from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Index, Table, Uuid

from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.tables.columns import one_of, set_by_clock
from benethos_officina_server.data.storage.tables.metadata import metadata


def _members(name: str, place: str, refers_to: str) -> Table:
    """Hold who has access to the places of one kind, the projects or the chats.

    Every such table has this form, so ``MemberTable`` works with each of them.
    ``place`` is the name of the column that says which project or chat it is.
    """
    return Table(
        name,
        metadata,
        Column(place, Uuid, ForeignKey(refers_to), primary_key=True, key="place_id"),
        # The row goes when the user is removed.
        Column(
            "user_id",
            Uuid,
            ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        one_of("access", Access, nullable=False),
        # When the user first got access. It stays when the access changes.
        set_by_clock("shared_at"),
        # The places of a user.
        Index(None, "user_id"),
    )


# Who has access to a project beside its owner.
project_members = _members("project_members", "project_id", "projects.id")
# Who has access to a chat beside the user who began it.
chat_members = _members("chat_members", "chat_id", "threads.id")

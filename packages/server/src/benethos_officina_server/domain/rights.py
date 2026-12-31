"""Say in one place whether a user may do something.

The mark of an administrator is the only difference between two users today. Roles, or
rights for a single project, would be added here.
"""

from __future__ import annotations

from enum import Enum, auto
from uuid import UUID

from benethos_officina_server.shared.users import User


class Act(Enum):
    """What a user wants to do."""

    MANAGE_USERS = auto()
    READ_EVERY_SIGN_IN = auto()
    CHANGE_SETTINGS_FOR_ALL = auto()


_FOR_ADMINISTRATORS = frozenset(
    {Act.MANAGE_USERS, Act.READ_EVERY_SIGN_IN, Act.CHANGE_SETTINGS_FOR_ALL}
)


class NotAllowedError(Exception):
    """The user may not do this."""


class UserGoneError(Exception):
    """The user who acts was removed or switched off a moment ago."""


def may(user: User, act: Act, project_id: UUID | None = None) -> bool:
    """Say whether a user may do something, in a project when it is about one.

    No project makes a difference yet.
    """
    return user.administrator or act not in _FOR_ADMINISTRATORS


def may_use_waiting(by: UUID | None, sent_by: UUID | None) -> bool:
    """Say whether a user may put a file that waits at a text, or drop it.

    Only the one who sent it may.
    """
    return by == sent_by


def may_see(by: UUID | None, private_to: UUID | None) -> bool:
    """Say whether a user sees a chat, or a run or a file of one, and may work with it.

    Only the user who opened the chat does. An administrator sees no more than others.
    ``private_to`` is that user. What belongs to a project has none and is open to all.
    """
    return private_to is None or by == private_to

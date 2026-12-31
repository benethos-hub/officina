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


_FOR_ADMINISTRATORS = frozenset({Act.MANAGE_USERS, Act.READ_EVERY_SIGN_IN})


class NotAllowedError(Exception):
    """The user may not do this."""


def may(user: User, act: Act, project_id: UUID | None = None) -> bool:
    """Say whether a user may do something, in a project when it is about one.

    No project makes a difference yet.
    """
    return user.administrator or act not in _FOR_ADMINISTRATORS

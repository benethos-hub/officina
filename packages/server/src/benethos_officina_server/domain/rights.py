"""Say in one place whether a user may do something.

The role is the only difference between two users today. What a further role allows, or
rights for a single project, would be added here.
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Final
from uuid import UUID

from benethos_officina_common.users import Role
from benethos_officina_server.shared.users import User


class Act(Enum):
    """What a user wants to do."""

    MANAGE_USERS = auto()
    READ_EVERY_SIGN_IN = auto()
    CHANGE_SETTINGS_FOR_ALL = auto()


# What each role allows beyond what every user may do.
_ALLOWED: Final[dict[Role, frozenset[Act]]] = {
    Role.ADMINISTRATOR: frozenset(
        {Act.MANAGE_USERS, Act.READ_EVERY_SIGN_IN, Act.CHANGE_SETTINGS_FOR_ALL}
    ),
    Role.USER: frozenset(),
}


class NotAllowedError(Exception):
    """The user may not do this."""


class UserGoneError(Exception):
    """The user who acts was removed or switched off a moment ago."""


def may(user: User, act: Act) -> bool:
    """Say whether a user may do something."""
    return act in _ALLOWED[user.role]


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

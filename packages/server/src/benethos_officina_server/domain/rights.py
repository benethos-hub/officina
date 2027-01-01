"""Say in one place whether a user may do something.

Each path of the server names the right that it needs, in ``web/paths.py``. Two users
differ in their role and in the chats that are theirs. In a project they do not.
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Final
from uuid import UUID

from benethos_officina_common.users import Role
from benethos_officina_server.shared.places import Place
from benethos_officina_server.shared.users import User


class Right(Enum):
    """What a request needs of the one who asks.

    The first three are about one place, which is a project or a chat. Each of them
    holds the one before it.
    """

    # Read what is there.
    READ = auto()
    # Let the agents there work: give them a task, write to them, stop them.
    OPERATE = auto()
    # Change the project or the chat itself.
    OWN = auto()
    # Be an administrator.
    ADMINISTER = auto()
    # Be signed in.
    SIGN_IN = auto()
    # Not even that.
    NOTHING = auto()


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


def has_right(user: User, right: Right, place: Place | None = None) -> bool:
    """Say whether a user has a right.

    ``place`` is the one that the right is about. Without it nobody has such a right.
    """
    match right:
        case Right.SIGN_IN | Right.NOTHING:
            return True
        case Right.ADMINISTER:
            return user.role == Role.ADMINISTRATOR
        case Right.READ | Right.OPERATE | Right.OWN:
            if place is None:
                return False
            # Every user has all three in every project.
            return place.project_id is not None or place.private_to == user.id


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


def may_hand_over(by: UUID, owner: UUID) -> bool:
    """Say whether a user may give a project to another one.

    Only its owner may, and an administrator is no exception. ``Right.OWN`` says less,
    since every user has it in every project.
    """
    return by == owner

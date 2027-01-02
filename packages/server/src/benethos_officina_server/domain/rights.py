"""Say in one place whether a user may do something.

Each path of the server names the right that it needs, in ``web/paths.py``. Two users
differ in their role and in the chats that are theirs. In a project they do not.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum, auto
from typing import Final
from uuid import UUID

from benethos_officina_common.users import Access, Role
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


class Ruling(Enum):
    """What ``has_right`` says. It counts as true for ``ALLOWED`` alone."""

    ALLOWED = auto()
    # The user may not do it. That there is something to do it with is no secret.
    REFUSED = auto()
    # The user does not see the place. The answer is that of an id which nothing has.
    UNKNOWN = auto()

    def __bool__(self) -> bool:
        return self is Ruling.ALLOWED


# What an access lets its user do. The owner does everything.
_LETS_DO: Final[Mapping[Access, frozenset[Right]]] = {
    Access.READ: frozenset({Right.READ}),
    Access.WRITE: frozenset({Right.READ, Right.OPERATE}),
}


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


def has_right(user: User, right: Right, place: Place | None = None) -> Ruling:
    """Say whether a user has a right.

    ``place`` is the one that the right is about. It is missing when nothing has the id
    that was asked for.
    """
    match right:
        case Right.SIGN_IN | Right.NOTHING:
            return Ruling.ALLOWED
        case Right.ADMINISTER:
            return _allowed_if(user.role == Role.ADMINISTRATOR)
        case Right.READ | Right.OPERATE | Right.OWN:
            return _at(user, right, place)


def _at(user: User, right: Right, place: Place | None) -> Ruling:
    if place is None:
        return Ruling.UNKNOWN
    if place.owner_id is None:
        # No project names its owner today, and every user does everything there.
        return Ruling.UNKNOWN if place.project_id is None else Ruling.ALLOWED
    if place.owner_id == user.id:
        return Ruling.ALLOWED
    if place.access is None:
        return Ruling.UNKNOWN
    return _allowed_if(right in _LETS_DO[place.access])


def _allowed_if(allowed: bool) -> Ruling:
    return Ruling.ALLOWED if allowed else Ruling.REFUSED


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

"""Say in one place whether a user may do something.

Each path of the server names the right that it needs, in ``web/paths.py``. Two users
differ in their role, in what is theirs, and in what its owner gave them an access to.
While ``projects_are_private`` says no, every user has the rights of the owner in every
project. To hand one over stays with its real owner, which ``is_owner`` says.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum, auto
from typing import Final
from uuid import UUID

from benethos_officina_common.users import OwnAccess, Role
from benethos_officina_server.shared.places import Place, projects_are_private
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


# What one may do at a place, by what one has there.
_LETS_DO: Final[Mapping[OwnAccess, frozenset[Right]]] = {
    OwnAccess.READ: frozenset({Right.READ}),
    OwnAccess.WRITE: frozenset({Right.READ, Right.OPERATE}),
    OwnAccess.OWNER: frozenset({Right.READ, Right.OPERATE, Right.OWN}),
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
            return has_right_at(user.id, right, place)


def has_right_at(by: UUID, right: Right, place: Place | None) -> Ruling:
    """Say whether a user has one of the three rights that are about a place."""
    has = None if place is None else access_at(by, place)
    return Ruling.UNKNOWN if has is None else _allowed_if(right in _LETS_DO[has])


def access_at(by: UUID, place: Place) -> OwnAccess | None:
    """Say what a user has at a project or a chat. One who does not see it has nothing.

    An administrator has no more than others. ``data/storage/project_access.py`` says
    the same of many projects.
    """
    is_open = place.project_id is not None and not projects_are_private()
    if is_open or by == place.owner_id:
        return OwnAccess.OWNER
    return None if place.access is None else OwnAccess(place.access)


def _allowed_if(allowed: bool) -> Ruling:
    return Ruling.ALLOWED if allowed else Ruling.REFUSED


def may_use_waiting(by: UUID | None, sent_by: UUID | None) -> bool:
    """Say whether a user may put a file that waits at a text, or drop it.

    Only the one who sent it may.
    """
    return by == sent_by


def may_see(by: UUID | None, private_to: UUID | None) -> bool:
    """Say whether a user sees a chat, or a run or a file of one, and may work with it.

    Only the user who opened the chat does. An administrator sees no more than others.
    ``private_to`` is that user. What belongs to a project has none and passes here.
    ``access_at`` says what a user has there.
    """
    return private_to is None or by == private_to


def is_owner(by: UUID, owner: UUID) -> bool:
    """Say whether a user really owns a project, or a chat.

    To give it to somebody else takes that, and an administrator is no exception.
    ``Right.OWN`` says less while every user has it in every project.
    """
    return by == owner

"""Where something belongs that a request is about."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal
from uuid import UUID

from benethos_officina_common.users import Access

# Whether a project is private until its owner shares it. Without it every user has the
# rights of the owner in every project.
_PRIVATE: Final[bool] = False

# What an id of a request can stand for.
Thing = Literal["project", "thread", "chat", "run", "agent", "point", "file"]


def projects_are_private() -> bool:
    """Say whether a project is for its owner, and for those who were given an access.

    The rule for one place asks it, in ``domain/rights.py``, and the one for a list, in
    ``data/storage/project_access.py``. Nothing else does.
    """
    return _PRIVATE


@dataclass(frozen=True, kw_only=True)
class Place:
    """A project or a chat, and how the one who asks stands to it."""

    # Missing for a chat, and for a file that waits for its text.
    project_id: UUID | None = None
    # Who owns the project, who began the chat, or who sent the file that waits.
    owner_id: UUID | None = None
    # What the owner gave to the one who asks. An access to a chat counts only while
    # the owner is there and switched on.
    access: Access | None = None

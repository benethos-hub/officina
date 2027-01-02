"""Where something belongs that a request is about."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from benethos_officina_common.users import Access

# What an id of a request can stand for.
Thing = Literal["project", "thread", "chat", "run", "agent", "point", "file"]


@dataclass(frozen=True, kw_only=True)
class Place:
    """A project or a chat, and how the one who asks stands to it."""

    # Missing for a chat, and for a file that waits for its text.
    project_id: UUID | None = None
    # Who began the chat, or who sent the file that waits. It is missing for a project,
    # since every user has every right there today.
    owner_id: UUID | None = None
    # What the owner gave to the one who asks. Nobody can give any today.
    access: Access | None = None

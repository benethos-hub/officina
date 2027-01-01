"""Where something belongs that a request is about."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.users import Access


@dataclass(frozen=True, kw_only=True)
class Place:
    """A project or a chat, and how the one who asks stands to it."""

    # Missing for a chat, and for a file that waits for its text.
    project_id: UUID | None = None
    # Who began the chat, or who sent the file that waits. No project names it today.
    owner_id: UUID | None = None
    # What the owner gave to the one who asks. Nobody can give any today.
    access: Access | None = None

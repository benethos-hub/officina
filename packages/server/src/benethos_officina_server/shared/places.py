"""Where something belongs that a request is about."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, kw_only=True)
class Place:
    """A project, or what one user alone sees. One of the two is missing."""

    project_id: UUID | None = None
    # The user whose chat it is, or who sent a file that still waits for its text.
    private_to: UUID | None = None

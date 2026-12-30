"""A user, as it is stored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class User:
    """Somebody who signs in. The password is never read with it."""

    id: UUID
    name: str
    administrator: bool
    # One that is switched off cannot sign in.
    active: bool
    # Until when a one-time password holds. Missing with a password of the own choice.
    one_time_until: datetime | None
    created_at: datetime

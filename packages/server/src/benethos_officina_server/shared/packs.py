"""What is stored about the pack of a repository."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.messaging.packs import LeftOut
from benethos_officina_common.states import PackState


@dataclass(frozen=True, kw_only=True)
class StoredPack:
    """The files of one commit of the repository of a project, packed for a person."""

    # That of the task for a worker too.
    id: UUID
    project_id: UUID
    state: PackState
    # The newest attempt of a worker. It is 0 while none has begun.
    attempt: int
    asked_at: datetime
    # When a worker was heard last, or when it came to its end.
    changed_at: datetime
    # The next ones are missing until the first part is there.
    commit: str | None
    committed_at: datetime | None
    # Missing too when no branch was checked out.
    branch: str | None
    # In bytes.
    size: int | None
    left_out: tuple[LeftOut, ...]
    more_left_out: int
    # Why there is none, in words for a person.
    reason: str | None

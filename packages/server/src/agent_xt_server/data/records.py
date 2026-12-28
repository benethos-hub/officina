"""What is stored, as the other layers see it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from agent_xt_common.events import Event


class RunState(StrEnum):
    OPENED = "opened"
    RUNNING = "running"
    FINISHED = "finished"
    FAILED = "failed"


@dataclass(frozen=True)
class Run:
    id: UUID
    task: str
    state: RunState
    opened_at: datetime


@dataclass(frozen=True)
class StoredEvent:
    """An event and its place in the order in which the server stored them."""

    position: int
    event: Event

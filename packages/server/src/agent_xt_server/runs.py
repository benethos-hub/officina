"""A run, its events and the rule for its state."""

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


_STATE_AFTER = {
    "agent_started": RunState.RUNNING,
    "agent_finished": RunState.FINISHED,
    "agent_failed": RunState.FAILED,
}


def state_after(state: RunState, kind: str) -> RunState:
    """Return the state of a run after an event of a kind."""
    return _STATE_AFTER.get(kind, state)

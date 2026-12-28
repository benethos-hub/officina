"""A run, its events and the rule for its state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from agent_xt_common.events import Event


class EventRefusedError(Exception):
    """An event does not fit to what is stored and never will."""


class UnknownRunError(EventRefusedError):
    """There is no run with this id."""


class SeqTakenError(EventRefusedError):
    """Another event of the same agent and run has this number already."""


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


class RunReader(Protocol):
    """What reads the stored runs. The API and the storage meet here."""

    async def runs(self) -> list[Run]:
        """Return every run, the newest first."""
        ...

    async def run(self, run_id: UUID) -> Run:
        """Return one run or raise ``UnknownRunError``."""
        ...

    async def events(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order."""
        ...


_STATE_AFTER = {
    "agent_started": RunState.RUNNING,
    "agent_finished": RunState.FINISHED,
    "agent_failed": RunState.FAILED,
}


def state_after(state: RunState, kind: str) -> RunState:
    """Return the state of a run after an event of a kind."""
    return _STATE_AFTER.get(kind, state)


def changes_state(kind: str) -> bool:
    """Say whether an event of a kind sets the state of its run."""
    return kind in _STATE_AFTER

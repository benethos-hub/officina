"""The runs: what opens one, what an event means for it and who reads them."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID, uuid4

from agent_xt_common.events import Event
from agent_xt_server.data.database import Database, NumberTakenError
from agent_xt_server.data.records import Run, RunState, StoredEvent

# The layers above take these from here and not from the data.
__all__ = [
    "EventRefusedError",
    "Run",
    "RunReader",
    "RunState",
    "Runs",
    "SeqTakenError",
    "StoredEvent",
    "UnknownRunError",
    "changes_state",
    "state_after",
]


class EventRefusedError(Exception):
    """An event does not fit to what is stored and never will."""


class UnknownRunError(EventRefusedError):
    """There is no run with this id."""


class SeqTakenError(EventRefusedError):
    """Another event of the same agent and run has this number already."""


class RunReader(Protocol):
    """What reads the stored runs."""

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


class Runs:
    """The runs of the server."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def open_run(self, task: str) -> UUID:
        """Store a new run and return its id."""
        run_id = uuid4()
        async with self._database.transaction() as data:
            await data.add_run(run_id, task, RunState.OPENED)
        return run_id

    async def add_event(self, event: Event) -> int | None:
        """Store an event, set the state of its run and return its position.

        Return ``None`` when the id of the event is known. Then nothing is
        written.
        """
        async with self._database.transaction() as data:
            # The lock lets the events of one run in one after another. A
            # reader that saw a position never misses a lower one.
            state = await data.lock_run(event.run_id)
            if state is None:
                raise UnknownRunError(str(event.run_id))
            try:
                position = await data.add_event(event)
            except NumberTakenError:
                raise SeqTakenError(str(event.id)) from None
            if position is None:
                return None
            following = state_after(state, event.kind)
            if following != state:
                await data.set_state(event.run_id, following)
            return position

    async def runs(self) -> list[Run]:
        """Return every run, the newest first."""
        async with self._database.transaction() as data:
            return await data.runs()

    async def run(self, run_id: UUID) -> Run:
        """Return one run or raise ``UnknownRunError``."""
        async with self._database.transaction() as data:
            run = await data.run(run_id)
        if run is None:
            raise UnknownRunError(str(run_id))
        return run

    async def events(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order."""
        async with self._database.transaction() as data:
            return await data.events(run_id, after, limit)

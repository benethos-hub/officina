"""Start a run, stop it and take it out of its line."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

from benethos_officina_common.states import RunState
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.closing import close_copies
from benethos_officina_server.domain.runs.first_agents import (
    add_run,
    first_agent,
    first_type,
)
from benethos_officina_server.domain.runs.line import ENDS, Effect, pass_on
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import UnknownRunError
from benethos_officina_server.domain.runs.states import set_state_of_run
from benethos_officina_server.domain.runs.stopping import stop_all
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.records import NewRun, Run


class NotWaitingError(Exception):
    """The run does not wait in a line. It has begun, or it is out of it."""


async def stop_run(data: Transaction, catalog: Catalog, run: Run) -> Effect:
    """Stop every agent of a run that is not at an end. The run is locked."""
    await stop_all(data, await data.agents.of_run(run.id))
    root, *_ = await data.agents.of_run(run.id)
    effect = await set_state_of_run(data, catalog, run, root)
    task_added = await close_copies(data, run.id)
    return replace(effect, task_added=effect.task_added or task_added)


class Runs:
    """What a person does with the runs. ``by`` is the user who does it."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def start(
        self, task: str, kind: str | None = None, *, by: UUID | None = None
    ) -> UUID:
        """Start a run that belongs to no thread and return its id.

        Raise what ``first_type`` and ``first_agent`` raise.
        """
        run_id = uuid4()
        root = first_agent(self._catalog, run_id, task, first_type(self._catalog, kind))
        async with self._database.transaction() as data:
            new = NewRun(id=run_id, task=task, state=RunState.OPENED, entered_by_id=by)
            await add_run(data, new, root)
        effect = Effect(run_changed=True, task_added=True)
        await pass_on(effect, run_id, self._tasks, self._live)
        return run_id

    async def stop(self, run_id: UUID, *, by: UUID | None = None) -> None:
        """Stop every agent of a run that is not at an end.

        A run that has ended stays as it is. Raise ``UnknownRunError`` when
        there is no such run.
        """
        await self._stop(run_id, by, only_waiting=False)

    async def take_out(self, run_id: UUID, *, by: UUID | None = None) -> None:
        """Take a run out of the line of its thread before it begins.

        Raise ``NotWaitingError`` when it does not wait, and ``UnknownRunError``
        when there is no such run.
        """
        await self._stop(run_id, by, only_waiting=True)

    async def _stop(self, run_id: UUID, by: UUID | None, *, only_waiting: bool) -> None:
        async with self._database.transaction() as data:
            run = await data.runs.lock(run_id)
            if run is None:
                raise UnknownRunError(str(run_id))
            if only_waiting and run.state != RunState.WAITING:
                raise NotWaitingError(str(run_id))
            if run.state not in ENDS:
                await data.runs.stopped_by(run_id, by)
            effect = await stop_run(data, self._catalog, run)
        await pass_on(effect, run_id, self._tasks, self._live)

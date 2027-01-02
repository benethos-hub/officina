"""Stop a run and take it out of its line."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from benethos_officina_common.states import RunState
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.places import need_right
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.closing import close_copies
from benethos_officina_server.domain.runs.line import ENDS, Effect, pass_on
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import UnknownRunError
from benethos_officina_server.domain.runs.states import set_state_of_run
from benethos_officina_server.domain.runs.stopping import stop_all
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.runs import Run


class NotWaitingError(Exception):
    """The run does not wait in a line. It has begun, or it is out of it."""


async def stop_run(data: Transaction, catalog: Catalog, run: Run) -> Effect:
    """Stop every agent of a run that is not at an end. The run is locked."""
    stopped = await stop_all(data, await data.agents.of_run(run.id))
    root, *_ = await data.agents.of_run(run.id)
    effect = await set_state_of_run(data, catalog, run, root)
    task_added = await close_copies(data, run.id)
    return replace(
        effect,
        task_added=effect.task_added or task_added,
        stopped=effect.stopped + stopped,
    )


class Runs:
    """What a person does with the runs. ``by`` is the user who does it.

    The user needs the right to let the agents of the project or the chat work. Each
    method can raise ``NotAllowedError``.
    """

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def stop(self, run_id: UUID, *, by: UUID) -> None:
        """Stop every agent of a run that is not at an end.

        A run that has ended stays as it is. Raise ``UnknownRunError`` when
        there is no such run.
        """
        await self._stop(run_id, by, only_waiting=False)

    async def take_out(self, run_id: UUID, *, by: UUID) -> None:
        """Take a run out of the line of its thread before it begins.

        Raise ``NotWaitingError`` when it does not wait, and ``UnknownRunError``
        when there is no such run.
        """
        await self._stop(run_id, by, only_waiting=True)

    async def _stop(self, run_id: UUID, by: UUID, *, only_waiting: bool) -> None:
        async with self._database.transaction() as data:
            run = await data.runs.lock(run_id)
            await need_right(
                data, Right.OPERATE, "run", run_id, by=by, unknown=UnknownRunError
            )
            if run is None:
                raise UnknownRunError(str(run_id))
            if only_waiting and run.state != RunState.WAITING:
                raise NotWaitingError(str(run_id))
            if run.state not in ENDS:
                await data.runs.stopped_by(run_id, by)
            effect = await stop_run(data, self._catalog, run)
        await pass_on(effect, run_id, self._tasks, self._live)

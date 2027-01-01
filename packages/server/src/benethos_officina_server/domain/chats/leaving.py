"""Stop what works in the chats of a user who is removed or switched off.

Nobody sees these chats afterwards. So nobody could stop an agent there.
"""

from __future__ import annotations

from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.line import Effect, pass_on
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.runs import stop_run
from benethos_officina_server.domain.tasks import Tasks

Stopped = list[tuple[UUID, Effect]]


class LeftBehind:
    """What belongs to users who are removed or switched off."""

    def __init__(self, live: Live, tasks: Tasks, catalog: Catalog) -> None:
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def stop_chats(self, data: Transaction, user_id: UUID, by: UUID) -> Stopped:
        """Stop every run in the chats of a user that works or waits.

        ``by`` is the user who does it to the other one. The user is locked, so no text
        comes into the chats meanwhile. Return what ``tell`` needs.
        """
        chats = await data.chats.lock_of_user(user_id)
        stopped = []
        # The last one in a line comes first. Otherwise the end of the one at work
        # would begin the next.
        for run in reversed(await data.runs.unfinished_in(chats)):
            await data.runs.stopped_by(run.id, by)
            stopped.append((run.id, await stop_run(data, self._catalog, run)))
        return stopped

    async def tell(self, stopped: Stopped) -> None:
        """Tell of the runs that were stopped, once the transaction has ended."""
        for run_id, effect in stopped:
            await pass_on(effect, run_id, self._tasks, self._live)

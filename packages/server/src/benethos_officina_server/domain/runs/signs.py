"""Take the signs of the requests that run now.

A sign is shown and not stored. A server that starts anew has none until the next
one of each worker.
"""

from __future__ import annotations

from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.shared.runs import Agent


class Signs:
    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def take(self, sign: RequestSign) -> None:
        """Show a sign, unless the turn of its agent is over."""
        async with self._database.transaction() as data:
            agent = await data.agents.one(sign.agent_id)
            run = await data.runs.one(sign.run_id)
        if run is not None and _is_of_open_turn(sign, agent):
            self._live.show(sign, run.private_to, run.project_id)


def _is_of_open_turn(sign: RequestSign, agent: Agent | None) -> bool:
    return (
        agent is not None
        and agent.run_id == sign.run_id
        and agent.turn == sign.turn
        # The last sign of a turn says that nothing runs any more.
        and (agent.turn_open or sign.phase is None)
    )

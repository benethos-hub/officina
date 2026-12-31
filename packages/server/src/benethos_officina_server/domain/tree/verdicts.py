"""Let a person decide on a command that the judge is unsure of."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.tree import (
    Accepted,
    AskVerdict,
    CallOutcome,
    NotAllowed,
)
from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import UnknownReceiverError
from benethos_officina_server.domain.tree.waiting import agent_at_work, give_result
from benethos_officina_server.shared.records import StoredCall


class NoSuchCommandError(Exception):
    """No such command waits for a person, or not any more."""


class Verdicts:
    """Takes the commands that wait, and what a person says about them."""

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def ask(self, request: AskVerdict) -> Accepted | NotAllowed | TurnOver:
        """Store a command. Its agent waits for the verdict."""
        async with self._database.transaction() as data:
            agent = await agent_at_work(data, request)
            if agent is None:
                return TurnOver()
            if agent.check is None or not agent.check.person:
                return NotAllowed(reason="Nobody is asked about a command here.")
            known = await data.calls.one(agent.id, request.step, request.call_id)
            if known is not None:
                if known.command != request.command:
                    # A verdict on one of them must not count for the other.
                    return NotAllowed(reason="Another call has the same id.")
                return Accepted()
            await data.calls.add(
                StoredCall(
                    agent_id=agent.id,
                    step=request.step,
                    call_id=request.call_id,
                    child_id=None,
                    outcome=None,
                    result=None,
                    command=request.command,
                    reason=request.reason,
                )
            )
        return Accepted()

    async def decide(
        self,
        agent_id: UUID,
        step: int,
        call_id: str,
        *,
        allowed: bool,
        by: UUID | None = None,
    ) -> None:
        """Take the verdict of a person on one command. ``by`` is the user.

        Raise ``UnknownReceiverError`` or ``NoSuchCommandError``.
        """
        async with self._database.transaction() as data:
            run_id = await data.agents.run_of(agent_id)
            if run_id is None:
                raise UnknownReceiverError(str(agent_id))
            await data.runs.lock(run_id)
            agent = await data.agents.lock(agent_id)
            call = await data.calls.one(agent_id, step, call_id)
            if (
                agent is None
                or agent.state != AgentState.WAITING
                or call is None
                or call.command is None
                or call.outcome is not None
            ):
                raise NoSuchCommandError(call_id)
            outcome: CallOutcome = "allowed" if allowed else "refused"
            goes_on = await give_result(data, call, outcome, by=by)
        if goes_on:
            self._tasks.wake()
        await self._live.tell(run_id, run_changed=False)

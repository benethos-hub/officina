"""A person asks an agent to compact its history."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from benethos_officina_common.messaging.turns import CompactionWish
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.states import is_at_end
from benethos_officina_server.domain.tree.messages import (
    UnknownReceiverError,
    lock_run_of,
    works_alone,
)
from benethos_officina_server.shared.runs import Agent


class WishRefusedError(Exception):
    """The agent cannot do this now. The text says why."""


class Wishes:
    """Keeps what a person asked an agent for until the agent does it.

    The agent begins with it before its next request. A wish wakes nobody.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def ask(self, agent_id: UUID, keep: str | None, *, by: UUID) -> None:
        """Ask an agent to compact its history. A second wish replaces the first.

        ``keep`` says what the summary has to hold. ``by`` is the user who asks. Raise
        ``UnknownReceiverError``, ``NotAllowedError`` or ``WishRefusedError``.
        """
        async with self._database.transaction() as data:
            agent = await _locked(data, agent_id, by)
            if is_at_end(agent):
                raise WishRefusedError("The agent is at its end.")
            run = await data.runs.one(agent.run_id)
            if run is not None and run.folds_to is not None:
                raise WishRefusedError(
                    "The agent folds the conversation so far. Its history is not"
                    " compacted."
                )
            if keep and await works_alone(data, agent.run_id):
                raise WishRefusedError(
                    "The agent makes a request to merge. It is not told what to keep."
                )
            if not await _has_worked(data, agent_id):
                raise WishRefusedError(
                    "The agent did nothing yet since its beginning or since its history"
                    " was compacted."
                )
            wish = CompactionWish(id=uuid4(), keep=keep, time=datetime.now(UTC))
            asked = replace(agent, wish=wish, wish_begun=False, wish_by_id=by)
            await data.agents.change(asked)
        await self._live.tell(agent.run_id, run_changed=False)

    async def take_back(self, agent_id: UUID, *, by: UUID) -> None:
        """Take a wish back. It raises the same as ``ask``."""
        async with self._database.transaction() as data:
            agent = await _locked(data, agent_id, by)
            if agent.wish is None:
                raise WishRefusedError("No wish waits at the agent.")
            if agent.wish_begun:
                raise WishRefusedError("The agent has begun to compact its history.")
            await data.agents.change(replace(agent, wish=None))
        await self._live.tell(agent.run_id, run_changed=False)


async def _has_worked(data: Transaction, agent_id: UUID) -> bool:
    """Say whether an agent did something since its beginning or its newest mark.

    The history begins with one message that is no answer. A mark is one too.
    """
    mark = await data.steps.newest_mark(agent_id)
    return await data.steps.messages_after(agent_id, mark) > (0 if mark else 1)


async def _locked(data: Transaction, agent_id: UUID, by: UUID) -> Agent:
    """Lock the run of an agent and then the agent. ``by`` lets it work there."""
    await lock_run_of(data, agent_id, Right.OPERATE, by=by)
    agent = await data.agents.lock(agent_id)
    if agent is None:
        raise UnknownReceiverError(str(agent_id))
    return agent

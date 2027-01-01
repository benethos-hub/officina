"""Take the events of the agents in."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from benethos_officina_common.messaging.event_data import AgentFailedData
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentWaits,
    BranchStored,
    Event,
)
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.storage.database import (
    Database,
    Transaction,
    is_of_database,
)
from benethos_officina_server.data.storage.runs import NumberTakenError
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.folding import fold_long_chat
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.folding import fold_when_long
from benethos_officina_server.domain.runs.closing import close_copies
from benethos_officina_server.domain.runs.ending import return_what_waits
from benethos_officina_server.domain.runs.line import Effect, pass_on
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.notices import tell_of_question
from benethos_officina_server.domain.runs.pausing import or_failure
from benethos_officina_server.domain.runs.states import (
    agent_after,
    has_turn,
    is_at_end,
    keep_branch,
    set_state_of_run,
)
from benethos_officina_server.domain.runs.stopping import stop_below
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.waiting import after_turn
from benethos_officina_server.shared.runs import Agent, Run


class EventRefusedError(Exception):
    """An event does not fit to what is stored and never will."""


class UnknownAgentError(EventRefusedError):
    """There is no such agent in such a run."""


class TurnOverError(EventRefusedError):
    """The turn of an event has ended, or a newer one began."""


class SeqTakenError(EventRefusedError):
    """Another event of the same agent has this number already."""


def is_fault_of_event(error: Exception) -> bool:
    """Say whether an event that was not stored can be the reason for it.

    It is not when the database is away or has another trouble of its own.
    """
    return not is_of_database(error)


class Events:
    """Stores the events and what they mean for an agent and its run."""

    def __init__(
        self,
        database: Database,
        live: Live,
        tasks: Tasks,
        catalog: Catalog,
        summaries: SummarySizes,
        *,
        pause_at_most: timedelta = timedelta(hours=24),
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog
        self._summaries = summaries
        self._pause_at_most = pause_at_most

    async def take(self, event: Event) -> None:
        """Store an event and pass it on. A known event changes nothing."""
        async with self._database.transaction() as data:
            # The lock lets the events of one run in one after another. A
            # reader that saw a position never misses a lower one.
            run = await data.runs.lock(event.run_id)
            agent = await data.agents.lock(event.agent_id)
            if run is None or agent is None or agent.run_id != run.id:
                raise UnknownAgentError(str(event.agent_id))
            if await data.events.is_known(event):
                return
            if not has_turn(agent, event.turn):
                raise TurnOverError(str(event.id))
            event = or_failure(agent, event, self._pause_at_most, datetime.now(UTC))
            effect = await store_event(data, self._catalog, run, agent, event)
            if isinstance(event, AgentFinished) and agent.parent_id is None:
                sizes = self._summaries
                begun = await fold_when_long(data, self._catalog, run, sizes)
                begun += await fold_long_chat(
                    data, self._catalog, run, sizes.texts_of_chat
                )
                effect = replace(effect, others=effect.others + begun)
        await pass_on(effect, run.id, self._tasks, self._live)

    async def give_up(self, event: Event, error: str) -> None:
        """Let an agent fail whose event cannot be stored.

        ``error`` is the kind of the error. When the turn is over nothing happens.
        """
        async with self._database.transaction() as data:
            run = await data.runs.lock(event.run_id)
            agent = await data.agents.lock(event.agent_id)
            if run is None or agent is None or agent.run_id != run.id:
                return
            if not has_turn(agent, event.turn):
                return
            why = (
                "The server could not store an event of the agent, because of an error"
                f" of its own: {error}. The log of the server says where it happened."
            )
            effect = await let_fail(
                data, self._catalog, run, agent, "EventNotStored", why
            )
        await pass_on(effect, run.id, self._tasks, self._live)


async def let_fail(
    data: Transaction, catalog: Catalog, run: Run, agent: Agent, error: str, why: str
) -> Effect:
    """Let an agent fail in its open turn, by an event of the server itself.

    The run and the agent are locked.
    """
    seq = await data.events.last_number(agent.id) + 1
    failed = AgentFailed(
        id=uuid4(),
        run_id=run.id,
        agent_id=agent.id,
        turn=agent.turn,
        seq=seq,
        time=datetime.now(UTC),
        data=AgentFailedData(error=error, message=cut_text(why)),
    )
    return await store_event(data, catalog, run, agent, failed)


async def store_event(
    data: Transaction, catalog: Catalog, run: Run, agent: Agent, event: Event
) -> Effect:
    """Store an event of the newest turn of an agent and what follows from it.

    The run and the agent are locked.
    """
    try:
        await data.events.add(event)
    except NumberTakenError:
        raise SeqTakenError(str(event.id)) from None
    after = agent_after(agent, event)
    if after != agent:
        await data.agents.change(after)
    task_added = False
    stopped: tuple[UUID, ...] = ()
    if not after.turn_open:
        await data.tasks.end(agent.id)
        if is_at_end(after):
            await return_what_waits(data, after)
            stopped = await stop_below(data, after)
            task_added = await close_copies(data, run.id)
        task_added |= await after_turn(data, after, event)
    left = isinstance(event, BranchStored) and await keep_branch(
        data, run, agent, event.data
    )
    asked: tuple[UUID, ...] = ()
    if isinstance(event, AgentWaits) and after.parent_id is None and after.question:
        asked = await tell_of_question(data, catalog, run, after.question)
    effect = await set_state_of_run(data, catalog, run, after)
    return replace(
        effect,
        run_changed=effect.run_changed or left,
        task_added=effect.task_added or task_added,
        others=effect.others + asked,
        stopped=effect.stopped + stopped,
    )

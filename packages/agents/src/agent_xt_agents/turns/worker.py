"""Take tasks from the server and work through them, one after another."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from uuid import uuid4

from pydantic_ai.models import Model

from agent_xt_agents.agent import RunnableAgent, build_agent
from agent_xt_agents.connection.opening import WorkerConnection
from agent_xt_agents.connection.tasks import TakenTask
from agent_xt_agents.copies.copies import Copies, CopyError
from agent_xt_agents.shared.errors import ServerConnectionError, TurnOverError
from agent_xt_agents.tools.calls import Tree
from agent_xt_agents.turns.closing import close_copy
from agent_xt_agents.turns.commands import commands_for
from agent_xt_agents.turns.conversation import Conversation
from agent_xt_agents.turns.reporting import Reporter
from agent_xt_agents.turns.turn import work_turn
from agent_xt_agents.turns.workplace import CopyOfAgent, Workplace
from agent_xt_common.messaging.turns import (
    AddStep,
    BeginTurn,
    Briefing,
    CloseCopy,
    GiveTurnBack,
    NothingToDo,
    ReadSteps,
    RemoveReadingCopy,
    Step,
    Task,
)

# How often a task is reported as in progress when no briefing says how long it
# may be silent. The server allows one second at the least. A task that is given to
# a second worker is worked on twice at the same time.
_SHORT_INTERVAL = 0.3
# How long to wait after a failure before the next task is asked for.
_AFTER_FAILURE = 1.0
# How long a worker that is stopped waits for the server to end its turn.
_GIVE_BACK_WITHIN = 3.0

_log = logging.getLogger(__name__)


class Worker:
    """Works on one task at a time.

    ``model_for`` returns the model behind a logical name. An agent without a
    working copy reads ``directory``. One request for a task waits
    ``task_wait`` seconds. The worker looks at the signal to stop between two
    requests.
    """

    def __init__(
        self,
        connection: WorkerConnection,
        model_for: Callable[[str], Model],
        directory: Path,
        copies: Copies,
        *,
        task_wait: float = 2.0,
    ) -> None:
        self._connection = connection
        self._model_for = model_for
        self._directory = directory
        self._copies = copies
        self._task_wait = task_wait

    async def run(self, stop: asyncio.Event) -> None:
        """Work until ``stop`` is set. A task at hand is then given back."""
        while not stop.is_set():
            try:
                taken = await self._connection.next_task(self._task_wait)
            except ServerConnectionError as error:
                _log.warning("No task could be asked for. %s", error)
                await asyncio.sleep(_AFTER_FAILURE)
                continue
            if taken is not None:
                await self._work_or_give_back(taken, stop)

    async def _work_or_give_back(self, taken: TakenTask, stop: asyncio.Event) -> None:
        if isinstance(taken.task, CloseCopy):
            # This is short, and half of it is of no use.
            await self._close(taken, taken.task)
            return
        if isinstance(taken.task, RemoveReadingCopy):
            # No run gets such a copy yet.
            await taken.confirm()
            return
        begin = BeginTurn(id=uuid4(), task=taken.task)
        working = asyncio.create_task(self._work(taken, begin))
        stopping = asyncio.create_task(stop.wait())
        try:
            await asyncio.wait({working, stopping}, return_when="FIRST_COMPLETED")
            if working.done():
                return
            working.cancel()
            await asyncio.wait({working})
            if not working.cancelled():
                return  # It ended at the last moment.
            await self._give_back(taken, begin)
        finally:
            stopping.cancel()
            working.cancel()

    async def _give_back(self, taken: TakenTask, begin: BeginTurn) -> None:
        """Give the turn back and then the task.

        The other way round the next worker could begin before the turn is over.
        """
        agent_id = begin.task.agent_id
        try:
            async with asyncio.timeout(_GIVE_BACK_WITHIN):
                await self._connection.give_turn_back(
                    GiveTurnBack(agent_id=agent_id, begun_by=begin.id)
                )
        except (ServerConnectionError, TimeoutError):
            _log.warning("The turn of agent %s counts as lost.", agent_id)
        with suppress(ServerConnectionError):
            await taken.give_back()
        _log.info("Agent %s goes to another worker.", agent_id)

    async def _work(self, taken: TakenTask, begin: BeginTurn) -> None:
        agent_id = begin.task.agent_id
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                briefing = await self._connection.begin_turn(begin)
            if isinstance(briefing, NothingToDo):
                _log.info("Agent %s needs no turn any more.", agent_id)
            else:
                _log.info("Agent %s began turn %s.", agent_id, briefing.turn)
                async with _in_progress(taken, briefing.confirm_within / 3):
                    await self._work_turn(begin.task, briefing)
                _log.info("Agent %s ended turn %s.", agent_id, briefing.turn)
            await taken.confirm()
        except TurnOverError:
            # Another worker has the agent, or it was stopped. When its task
            # comes again, the server says that it needs no turn.
            _log.warning("The turn of agent %s is over.", agent_id)
        except ServerConnectionError as error:
            # The task comes again, here or at another worker.
            _log.warning("Agent %s was let go. %s", agent_id, error)
        except Exception as error:
            _log.error("Agent %s was let go: %s", agent_id, type(error).__name__)

    async def _close(self, taken: TakenTask, task: CloseCopy) -> None:
        owner = task.working_copy.owner
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                closed = await close_copy(self._copies, task, taken.attempt)
                await self._connection.copy_closed(closed)
            await taken.confirm()
            _log.info("The copy of agent %s is closed.", owner)
        except (CopyError, ServerConnectionError) as error:
            # The task comes again, here or at another worker.
            _log.warning("The copy of agent %s is not closed yet. %s", owner, error)
        except Exception as error:
            name = type(error).__name__
            _log.error("The copy of agent %s is not closed yet: %s", owner, name)

    async def _work_turn(self, task: Task, briefing: Briefing) -> None:
        async def store(step: Step) -> None:
            await self._connection.add_step(
                AddStep(agent_id=task.agent_id, turn=briefing.turn, step=step, takes=())
            )

        reporter = Reporter(
            task.run_id,
            task.agent_id,
            briefing.turn,
            briefing.last_seq,
            self._connection.report,
        )
        conversation = Conversation(await self._stored_steps(task, briefing), store)
        tree = Tree(self._connection, task.agent_id, briefing.turn)
        copy = None
        if task.working_copy is not None:
            copy = CopyOfAgent(
                self._copies,
                task.run_id,
                task.working_copy,
                own=task.working_copy.owner == task.agent_id,
                new=briefing.last_step == 0,
            )
        commands = commands_for(
            briefing, self._copies, task.working_copy, self._model_for, reporter
        )
        workplace = Workplace(self._directory, tree, copy, commands)
        await work_turn(self._build, briefing, conversation, workplace, reporter)

    def _build(self, briefing: Briefing) -> RunnableAgent:
        return build_agent(briefing, self._model_for(briefing.type.model))

    async def _stored_steps(self, task: Task, briefing: Briefing) -> list[Step]:
        steps: list[Step] = []
        while len(steps) < briefing.last_step:
            page = await self._connection.read_steps(
                ReadSteps(agent_id=task.agent_id, after=len(steps))
            )
            if not page.steps:
                raise ServerConnectionError("The server gave fewer steps than it has.")
            steps += page.steps
        return steps


@asynccontextmanager
async def _in_progress(taken: TakenTask, interval: float) -> AsyncIterator[None]:
    """Report a task as in progress until the block ends."""

    async def report() -> None:
        while True:
            try:
                await taken.in_progress()
            except ServerConnectionError as error:
                _log.warning("A task was not reported as in progress. %s", error)
            await asyncio.sleep(interval)

    reporting = asyncio.create_task(report())
    try:
        yield
    finally:
        reporting.cancel()
        with suppress(asyncio.CancelledError):
            await reporting

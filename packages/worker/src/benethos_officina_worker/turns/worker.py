"""Take tasks from the server and work through them, one after another."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Collection
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from pydantic_ai.models import Model

from benethos_officina_common.messaging.giving_back import GiveTurnBack
from benethos_officina_common.messaging.turns import (
    BeginTurn,
    BringIn,
    CloseCopy,
    NothingToDo,
    PackRepository,
    RemoveReadingCopy,
    Task,
)
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.connection.tasks import TakenTask
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.sources import Sources
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.contents import Contents
from benethos_officina_worker.shared.errors import (
    ConnectionGoneError,
    ServerConnectionError,
    TurnOverError,
)
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.shared.places import kind_and_place
from benethos_officina_worker.turns.assembly import Means, work_on
from benethos_officina_worker.turns.closing import bring_result_in, close_copy, let_go
from benethos_officina_worker.turns.packing import pack_repository
from benethos_officina_worker.turns.presence import Presence, sign_of
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.workplace import Making

# How often a task is reported as in progress when no briefing says how long it
# may be silent. The server allows one second at the least. A task that is given to
# a second worker is worked on twice at the same time.
_SHORT_INTERVAL = 0.3
# How long to wait after a failure before the next task is asked for.
_AFTER_FAILURE = 1.0
# How long a worker that is stopped waits for the server to end its turn.
_GIVE_BACK_WITHIN = 3.0
# A part of that time goes to the events that the server has not read yet.
_EVENTS_WITHIN = 2.0
_BETWEEN = 0.05
# After so many attempts the files that a run was given to read stay.
_ATTEMPTS = 3

_log = logging.getLogger(__name__)


@dataclass
class _Turn:
    """How far a turn is, for a worker that ends it before its time."""

    ended: bool = False
    reporter: Reporter | None = None
    making: Making = field(default_factory=Making)


class Worker:
    """Works on one task at a time.

    ``model_for`` returns the model behind a logical name, for requests with the
    given marks. ``searcher`` does so for the model that searches the web. Without
    one no agent searches. ``models`` are the logical names that the server is told of.
    One request for a task waits ``task_wait`` seconds. The worker looks at the signal
    to stop between two requests. While a model answers, a sign of it goes out at least
    every ``sign_interval`` seconds. While its provider is away it is asked again for up
    to ``repeat_within`` seconds.
    """

    def __init__(
        self,
        connection: WorkerConnection,
        model_for: Callable[[str, Marks], Model],
        copies: Copies,
        searcher: Callable[[Marks], Model] | None = None,
        *,
        models: Collection[str] = (),
        task_wait: float = 2.0,
        sign_interval: float = 3.0,
        repeat_within: float = 600.0,
    ) -> None:
        self._connection = connection
        self._copies = copies
        containers = copies.containers
        self._means = Means(
            connection,
            model_for,
            copies,
            searcher,
            sources=Sources(copies.folder, containers),
            contents=None if containers is None else Contents(containers),
            reader=None if containers is None else Reader(containers),
            sign_interval=sign_interval,
            repeat_within=repeat_within,
        )
        self._task_wait = task_wait
        self._presence = Presence(
            sign_of(models, copies, searches=searcher is not None),
            connection.send_worker_sign,
        )

    async def run(self, stop: asyncio.Event) -> None:
        """Work until ``stop`` is set. A task at hand is then given back.

        The server is told meanwhile that the worker is there.
        """
        async with self._presence.shown():
            await self._take_tasks(stop)

    async def _take_tasks(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                taken = await self._connection.next_task(self._task_wait)
            except ConnectionGoneError:
                # Whatever starts the worker can start it again.
                raise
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
        if isinstance(taken.task, BringIn):
            await self._bring_in(taken, taken.task)
            return
        if isinstance(taken.task, PackRepository):
            await self._pack(taken, taken.task)
            return
        if isinstance(taken.task, RemoveReadingCopy):
            await self._remove_files(taken, taken.task.run_id)
            return
        async with self._connection.stop_of(taken.task.agent_id) as stopped:
            await self._work_until_stopped(taken, taken.task, stop, stopped)

    async def _work_until_stopped(
        self, taken: TakenTask, task: Task, stop: asyncio.Event, stopped: asyncio.Event
    ) -> None:
        """Work on a turn until the worker is told to stop or its agent is stopped."""
        begin = BeginTurn(id=uuid4(), task=task)
        turn = _Turn()
        working = asyncio.create_task(self._work(taken, begin, turn))
        stopping = {asyncio.create_task(one.wait()) for one in (stop, stopped)}
        try:
            await asyncio.wait({working, *stopping}, return_when="FIRST_COMPLETED")
            if working.done():
                return
            if not turn.ended:
                working.cancel()
            await asyncio.wait({working})
            if not working.cancelled():
                return  # It ended at the last moment.
            if stopped.is_set():
                _log.info("Agent %s was stopped.", task.agent_id)
                await self._let_go(taken, turn.making)
                return
            await self._give_back(taken, begin, turn)
        finally:
            for one in stopping:
                one.cancel()
            working.cancel()

    async def _let_go(self, taken: TakenTask, making: Making) -> None:
        """Be done with the task of an agent that was stopped.

        The server has ended the turn, and the agent gets no other one. A place that is
        still being made would stay, since its closing can have come before it. So the
        task is given back once the place is there. The server then lets it be closed.
        """
        with suppress(ServerConnectionError):
            if not making.goes_on:
                await taken.confirm()
                return
            async with _in_progress(taken, _SHORT_INTERVAL):
                await making.ended()
            await taken.give_back()

    async def _give_back(self, taken: TakenTask, begin: BeginTurn, turn: _Turn) -> None:
        """Give the turn back and then the task.

        The other way round the next worker could begin before the turn is over.
        """
        agent_id = begin.task.agent_id
        try:
            async with asyncio.timeout(_GIVE_BACK_WITHIN):
                await self._end_turn(begin, turn)
        except (ServerConnectionError, TimeoutError):
            _log.warning("The turn of agent %s counts as lost.", agent_id)
        with suppress(ServerConnectionError):
            await taken.give_back()
        _log.info("Agent %s goes to another worker.", agent_id)

    async def _end_turn(self, begin: BeginTurn, turn: _Turn) -> None:
        """End a turn before its end, once the server has read its events.

        A server that stays behind drops those that it reads later.
        """
        over = GiveTurnBack(agent_id=begin.task.agent_id, begun_by=begin.id)
        if turn.reporter is not None:
            last = over.model_copy(update={"last_seq": turn.reporter.last_seq})
            with suppress(TimeoutError):
                async with asyncio.timeout(_EVENTS_WITHIN):
                    while not await self._connection.give_turn_back(last):
                        await asyncio.sleep(_BETWEEN)
                    return
            _log.warning("Not every event reached the server in time.")
        await self._connection.give_turn_back(over)

    async def _work(self, taken: TakenTask, begin: BeginTurn, turn: _Turn) -> None:
        """Work through a turn and confirm its task.

        It has ended once its last event is stored. From then on nothing is given back.
        The server can still have that event before it. With the turn given back
        it would drop the event, and the confirmed task does not come again.
        """
        agent_id = begin.task.agent_id
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                briefing = await self._connection.begin_turn(begin)
            if isinstance(briefing, NothingToDo):
                _log.info("Agent %s needs no turn any more.", agent_id)
            else:
                _log.info("Agent %s began turn %s.", agent_id, briefing.turn)
                async with _in_progress(taken, briefing.confirm_within / 3):
                    turn.reporter = Reporter(
                        begin.task.run_id,
                        agent_id,
                        briefing.turn,
                        briefing.last_seq,
                        self._connection.report,
                    )
                    await work_on(
                        self._means, begin.task, briefing, turn.reporter, turn.making
                    )
                    turn.ended = True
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
            _log.error("Agent %s was let go: %s", agent_id, kind_and_place(error))

    async def _close(self, taken: TakenTask, task: CloseCopy) -> None:
        owner = task.workplace.owner
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                copies = self._copies.made_from(task.source)
                closed = await close_copy(copies, task, taken.attempt)
                await self._connection.copy_closed(closed)
                await let_go(copies, task.workplace)
            await taken.confirm()
            _log.info("The copy of agent %s is closed.", owner)
        except (CopyError, ServerConnectionError) as error:
            # The task comes again, here or at another worker.
            _log.warning("The copy of agent %s is not closed yet. %s", owner, error)
        except Exception as error:
            what = kind_and_place(error)
            _log.error("The copy of agent %s is not closed yet: %s", owner, what)

    async def _bring_in(self, taken: TakenTask, task: BringIn) -> None:
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                brought = await bring_result_in(self._copies, task, taken.attempt)
                await self._connection.brought_in(brought)
            await taken.confirm()
            _log.info("The result of run %s: %s.", task.run_id, brought.state)
        except (CopyError, ServerConnectionError) as error:
            # The task comes again, here or at another worker.
            _log.warning("The result of run %s waits. %s", task.run_id, error)
        except Exception as error:
            what = kind_and_place(error)
            _log.error("The result of run %s waits: %s", task.run_id, what)

    async def _pack(self, taken: TakenTask, task: PackRepository) -> None:
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                done = await pack_repository(
                    self._copies, task, taken.attempt, self._connection.tell_of_pack
                )
            # A person waits for it, so another worker gets the task at once.
            await (taken.confirm() if done else taken.give_back())
        except ServerConnectionError as error:
            # The task comes again, here or at another worker.
            _log.warning("The pack of a repository waits. %s", error)
        except Exception as error:
            _log.error("The pack of a repository waits: %s", kind_and_place(error))

    async def _remove_files(self, taken: TakenTask, run_id: UUID) -> None:
        """Remove what a run was given to read. It holds no work of an agent."""
        try:
            async with _in_progress(taken, _SHORT_INTERVAL):
                await asyncio.to_thread(self._copies.remove_for_reading, run_id)
        except OSError as error:
            _log.warning("Files of run %s stay. %s", run_id, type(error).__name__)
            if taken.attempt < _ATTEMPTS:
                return  # The task comes again, here or at another worker.
        with suppress(ServerConnectionError):
            await taken.confirm()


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
        # What cancels this task itself meanwhile has to come through.
        await asyncio.gather(reporting, return_exceptions=True)

"""The connection of a worker to the server, over NATS.

This is the only module of the package that imports ``nats``. Each way it
can fail ends in a ``ServerConnectionError`` with one plain sentence. The
sentence never holds the address or the password.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import Error as NatsError
from nats.errors import NoRespondersError
from nats.js.client import JetStreamContext
from nats.js.errors import APIError, NoStreamResponseError
from pydantic import BaseModel, TypeAdapter

from agent_xt_common import subjects
from agent_xt_common.events import ID_HEADER, ContractError, Event, event_to_bytes
from agent_xt_common.messages import (
    Refused,
    TurnOver,
    answer_from_bytes,
    from_bytes,
    to_bytes,
)
from agent_xt_common.tree import (
    TREE_ANSWER,
    Accepted,
    AnswerAgent,
    AskAbove,
    NotAllowed,
    SpawnAgent,
    TreeCall,
)
from agent_xt_common.turns import (
    ADD_STEP_ANSWER,
    BEGIN_TURN_ANSWER,
    READ_STEPS_ANSWER,
    AddStep,
    BeginTurn,
    Briefing,
    NothingToDo,
    ReadSteps,
    StepsPage,
    Task,
)

_log = logging.getLogger(__name__)

# The waits between two attempts, in seconds.
_FIRST_WAIT = 0.1
_LONGEST_WAIT = 2.0


class ServerConnectionError(Exception):
    """The server could not be reached or did not do what it was asked."""


class ServerAwayError(ServerConnectionError):
    """The server or NATS does not answer. A later attempt can succeed."""


class TurnOverError(Exception):
    """A newer turn of the agent began, or the agent is at its end."""


class TakenTask:
    """A task that this worker holds until it confirms it or gives it back."""

    def __init__(
        self, task: Task, message: Msg, client: Client, timeout: float
    ) -> None:
        self.task = task
        self._message = message
        self._client = client
        self._timeout = timeout

    async def in_progress(self) -> None:
        """Say that the worker still works on the task."""
        try:
            await self._message.in_progress()
        except NatsError as error:
            raise _broken(error) from None

    async def confirm(self) -> None:
        """Say that the task is done. It does not come again."""
        try:
            await self._message.ack_sync(self._timeout)
        except (NatsError, TimeoutError) as error:
            raise _broken(error) from None

    async def give_back(self) -> None:
        """Let another worker have the task at once."""
        try:
            await self._message.nak()
            await self._client.flush()
        except (NatsError, TimeoutError) as error:
            raise _broken(error) from None


class WorkerConnection:
    """An open connection. ``connect`` makes one.

    What the server is asked is asked again for ``patience`` seconds while it
    does not answer. Every request and every event is safe to repeat.
    """

    def __init__(
        self, client: Client, prefix: str, *, timeout: float, patience: float
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._timeout = timeout
        self._patience = patience
        self._tasks: JetStreamContext.PullSubscription | None = None

    async def next_task(self, wait: float) -> TakenTask | None:
        """Take the next task, or return ``None`` when none comes in time."""
        try:
            if self._tasks is None:
                self._tasks = await self._client.jetstream().pull_subscribe_bind(
                    subjects.TASK_CONSUMER, subjects.tasks_stream(self._prefix)
                )
            (message,) = await self._tasks.fetch(1, timeout=wait)
        except TimeoutError:
            return None
        except NatsError as error:
            raise _broken(error) from None
        try:
            task = from_bytes(Task, message.data)
        except ContractError:
            _log.warning("A task does not follow the contract and is dropped.")
            await message.term()
            return None
        return TakenTask(task, message, self._client, self._timeout)

    async def begin_turn(self, request: BeginTurn) -> Briefing | NothingToDo:
        subject = subjects.begin_turn(self._prefix)
        return _accepted(await self._ask(subject, request, BEGIN_TURN_ANSWER))

    async def add_step(self, request: AddStep) -> None:
        """Store a step, or raise ``TurnOverError``."""
        subject = subjects.add_step(self._prefix)
        answer = _accepted(await self._ask(subject, request, ADD_STEP_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError

    async def read_steps(self, request: ReadSteps) -> StepsPage:
        subject = subjects.read_steps(self._prefix)
        return _accepted(await self._ask(subject, request, READ_STEPS_ANSWER))

    async def spawn_agent(self, request: SpawnAgent) -> Accepted | NotAllowed:
        """Ask for a child of an agent, or raise ``TurnOverError``."""
        return await self._call(subjects.spawn_agent(self._prefix), request)

    async def ask_above(self, request: AskAbove) -> Accepted | NotAllowed:
        """Send a question up, or raise ``TurnOverError``."""
        return await self._call(subjects.ask_above(self._prefix), request)

    async def answer_agent(self, request: AnswerAgent) -> Accepted | NotAllowed:
        """Send an answer to a child, or raise ``TurnOverError``."""
        return await self._call(subjects.answer_agent(self._prefix), request)

    async def _call(self, subject: str, request: TreeCall) -> Accepted | NotAllowed:
        answer = _accepted(await self._ask(subject, request, TREE_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def report(self, event: Event) -> None:
        """Hand an event to JetStream and wait until it is stored.

        The message carries the id of the event. An event that is reported
        again is stored once.
        """

        subject = subjects.events_of_agent(event.run_id, event.agent_id, self._prefix)

        async def attempt() -> None:
            try:
                await self._client.jetstream().publish(
                    subject,
                    event_to_bytes(event),
                    timeout=self._timeout,
                    headers={ID_HEADER: str(event.id)},
                )
            except NoStreamResponseError:
                raise ServerAwayError("No stream stores the event.") from None
            except APIError:
                raise ServerConnectionError("The stream refused the event.") from None
            except TimeoutError:
                raise ServerAwayError(
                    "The stream did not confirm the event in time."
                ) from None
            except NatsError as error:
                raise _broken(error) from None

        await self._patiently(attempt)

    async def _ask[Answer](
        self, subject: str, request: BaseModel, form: TypeAdapter[Answer]
    ) -> Answer:
        async def attempt() -> Answer:
            try:
                message = await self._client.request(
                    subject, to_bytes(request), timeout=self._timeout
                )
                return answer_from_bytes(form, message.data)
            except NoRespondersError:
                raise ServerAwayError("No server answers the request.") from None
            except TimeoutError:
                raise ServerAwayError("The server did not answer in time.") from None
            except ContractError:
                raise ServerConnectionError(
                    "The answer of the server is not valid."
                ) from None
            except NatsError as error:
                raise _broken(error) from None

        return await self._patiently(attempt)

    async def _patiently[Result](
        self, attempt: Callable[[], Awaitable[Result]]
    ) -> Result:
        """Try again while the server is away, until the patience ends."""
        loop = asyncio.get_running_loop()
        end = loop.time() + self._patience
        wait = _FIRST_WAIT
        while True:
            try:
                return await attempt()
            except ServerAwayError:
                if loop.time() + wait > end:
                    raise
            await asyncio.sleep(wait)
            wait = min(wait * 2, _LONGEST_WAIT)


def _accepted[Answer](answer: Answer | Refused) -> Answer:
    if isinstance(answer, Refused):
        raise ServerConnectionError(f"The server refused: {answer.reason}")
    return answer


def _broken(error: Exception) -> ServerAwayError:
    return ServerAwayError(f"The connection to NATS failed: {type(error).__name__}.")


@asynccontextmanager
async def connect(
    address: str,
    user: str,
    password: str,
    prefix: str = subjects.DEFAULT_PREFIX,
    *,
    timeout: float = 5.0,
    patience: float = 60.0,
) -> AsyncIterator[WorkerConnection]:
    """Connect to NATS as a worker and close the connection at the end.

    ``timeout`` is the longest wait in seconds, for the connection and for
    each answer. A connection that is lost later is joined again, and what the
    server is asked meanwhile is asked again for ``patience`` seconds.
    """
    subjects.all_events(prefix)  # Refuses a prefix that is no token.
    client = Client()
    try:
        await _open(client, address, user, password, timeout)
        yield WorkerConnection(client, prefix, timeout=timeout, patience=patience)
    finally:
        # Also after a failure: a refused connection still holds its socket.
        await client.close()


async def _open(
    client: Client, address: str, user: str, password: str, timeout: float
) -> None:
    refused = False

    async def note(error: Exception) -> None:
        nonlocal refused
        refused = "authorization violation" in str(error).lower()
        _log.warning("NATS reported an error: %s", type(error).__name__)

    try:
        async with asyncio.timeout(timeout):
            await client.connect(
                address,
                user=user,
                password=password,
                error_cb=note,
                # NATS tries again without an end. The timeout ends the
                # first attempts.
                max_reconnect_attempts=-1,
            )
    except TimeoutError:
        if refused:
            raise ServerConnectionError(
                "NATS refused the user or its password."
            ) from None
        raise ServerConnectionError("NATS did not answer in time.") from None
    except (NatsError, OSError, ValueError) as error:
        raise _broken(error) from None

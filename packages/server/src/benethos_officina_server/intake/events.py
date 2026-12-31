"""Take the events from the stream and hand them to the domain."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import Error as NatsError

from benethos_officina_common.messages import ContractError
from benethos_officina_common.messaging.events import ID_HEADER, Event, event_from_bytes
from benethos_officina_common.messaging.subjects import SubjectError, run_and_agent
from benethos_officina_server.data.messaging.consumer import Consumer, NoMessagesError
from benethos_officina_server.domain.turns.events import (
    EventRefusedError,
    is_fault_of_event,
)
from benethos_officina_server.intake.places import place_of

_CONSUMER = "server"
# An event that failed so many times in a row is dropped. It holds up all others.
_MOST_FAILURES = 10

_log = logging.getLogger(__name__)

TakeEvent = Callable[[Event], Awaitable[None]]
GiveUp = Callable[[Event, str], Awaitable[None]]


class Intake:
    """Hand each event of the stream on, in order.

    ``take_event`` stores an event. It is called again after a failure, and
    an event can come twice. ``give_up`` gets one that is dropped since it failed
    again and again, with the kind of the error.

    One request for a message waits ``request_wait`` seconds. The loop looks
    at the signal to stop between two requests.
    """

    def __init__(
        self,
        client: Client,
        prefix: str,
        take_event: TakeEvent,
        give_up: GiveUp,
        *,
        retry_after: float = 1.0,
        request_wait: float = 1.0,
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._take_event = take_event
        self._give_up = give_up
        # The place of an event in the stream and how often it failed. The server counts
        # itself, since NATS counts what failed because of the database too.
        self._failures = (0, 0)
        self._retry_after = retry_after
        self._request_wait = request_wait

    async def run(self, stream: str, stop: asyncio.Event) -> None:
        """Take events until ``stop`` is set."""
        consumer = Consumer(self._client, stream, _CONSUMER)
        await consumer.open()
        try:
            while not stop.is_set():
                await self._take_next(consumer)
        finally:
            await consumer.close()

    async def _take_next(self, consumer: Consumer) -> None:
        try:
            message = await consumer.next(self._request_wait)
            if message is not None:
                await self._take(message)
        except (NatsError, NoMessagesError) as error:
            # A message that was not confirmed comes again.
            _log.warning(
                "The intake got no message: %s, %s", type(error).__name__, error
            )
            await asyncio.sleep(self._retry_after)

    async def _take(self, message: Msg) -> None:
        event: Event | None = None
        try:
            event = self._event_of(message)
            await self._take_event(event)
        except (ContractError, EventRefusedError) as error:
            _log.warning(
                "An event was dropped: %s, subject %r, id %s",
                type(error).__name__,
                message.subject,
                _id_of(message),
            )
            await message.term()
            return
        except Exception as error:
            _log_failure("An event could not be stored", message, error)
            if self._fails_for_good(message, error):
                await self._drop(message, event, type(error).__name__)
            else:
                await message.nak(delay=self._retry_after)
            return
        await message.ack()

    def _fails_for_good(self, message: Msg, error: Exception) -> bool:
        """Count a failure of an event and say whether it was the last one."""
        if not is_fault_of_event(error):
            return False
        place = message.metadata.sequence.stream
        before, times = self._failures
        self._failures = (place, times + 1 if place == before else 1)
        return self._failures[1] >= _MOST_FAILURES

    async def _drop(self, message: Msg, event: Event | None, error: str) -> None:
        """Let the agent of an event fail and take the event out of the way."""
        try:
            if event is not None:
                await self._give_up(event, error)
        except Exception as second:
            _log_failure("An agent could not fail for its event", message, second)
            if not is_fault_of_event(second):
                await message.nak(delay=self._retry_after)
                return
        _log.error("The event %s was dropped after the last attempt.", _id_of(message))
        await message.term()

    def _event_of(self, message: Msg) -> Event:
        if set(message.headers or {}) - {ID_HEADER}:
            raise ContractError("the message has a header that is not allowed")
        event = event_from_bytes(message.data)
        try:
            named = run_and_agent(message.subject, self._prefix)
        except SubjectError:
            raise ContractError("the subject names no run and agent") from None
        if named != (event.run_id, event.agent_id):
            raise ContractError("the subject names another run or agent")
        return event


def _log_failure(what: str, message: Msg, error: Exception) -> None:
    """Write a failure into the log. Never its text, since that can hold data."""
    _log.error(
        "%s: %s in %s, subject %r, id %s, delivery %s",
        what,
        type(error).__name__,
        place_of(error),
        message.subject,
        _id_of(message),
        message.metadata.num_delivered,
    )


def _id_of(message: Msg) -> str:
    """Return the id of a message. A worker can write any text there."""
    try:
        return str(UUID((message.headers or {}).get(ID_HEADER, "")))
    except ValueError:
        return "unknown"

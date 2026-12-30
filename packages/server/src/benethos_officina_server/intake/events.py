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
from benethos_officina_server.domain.turns.events import EventRefusedError

_CONSUMER = "server"

_log = logging.getLogger(__name__)

TakeEvent = Callable[[Event], Awaitable[None]]


class Intake:
    """Hand each event of the stream on, in order.

    ``take_event`` stores an event. It is called again after a failure, and
    an event can come twice.

    One request for a message waits ``request_wait`` seconds. The loop looks
    at the signal to stop between two requests.
    """

    def __init__(
        self,
        client: Client,
        prefix: str,
        take_event: TakeEvent,
        *,
        retry_after: float = 1.0,
        request_wait: float = 1.0,
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._take_event = take_event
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
            _log.error("An event could not be stored: %s", type(error).__name__)
            await message.nak(delay=self._retry_after)
            return
        await message.ack()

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


def _id_of(message: Msg) -> str:
    """Return the id of a message. A worker can write any text there."""
    try:
        return str(UUID((message.headers or {}).get(ID_HEADER, "")))
    except ValueError:
        return "unknown"

"""Take the events from the stream and hand them to the domain."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import Error as NatsError

from agent_xt_common.events import ID_HEADER, ContractError, Event, event_from_bytes
from agent_xt_common.subjects import SubjectError, run_and_agent
from agent_xt_server.data.consumer import Consumer, NoMessagesError
from agent_xt_server.domain.runs import EventRefusedError, StoredEvent

_CONSUMER = "server"

_log = logging.getLogger(__name__)

AddEvent = Callable[[Event], Awaitable[int | None]]
OnStored = Callable[[StoredEvent], Awaitable[None]]


class Intake:
    """Store each event of the stream once and in order.

    ``add_event`` stores an event and returns its position, or ``None`` when
    it is known. ``on_stored`` is called after each event that is new.

    One request for a message waits ``request_wait`` seconds. The loop looks
    at the signal to stop between two requests.
    """

    def __init__(
        self,
        client: Client,
        prefix: str,
        add_event: AddEvent,
        on_stored: OnStored,
        *,
        retry_after: float = 1.0,
        request_wait: float = 1.0,
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._add_event = add_event
        self._on_stored = on_stored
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
            position = await self._add_event(event)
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
        if position is not None:
            await self._announce(StoredEvent(position, event))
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

    async def _announce(self, stored: StoredEvent) -> None:
        # The event is stored. A failure here must not bring it back.
        try:
            await self._on_stored(stored)
        except Exception:
            _log.exception("An event was stored and could not be passed on")


def _id_of(message: Msg) -> str:
    """Return the id of a message. A worker can write any text there."""
    try:
        return str(UUID((message.headers or {}).get(ID_HEADER, "")))
    except ValueError:
        return "unknown"

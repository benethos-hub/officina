"""Take the events from the stream and hand them to the storage."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from uuid import UUID

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import Error as NatsError
from nats.js import JetStreamContext
from nats.js.api import AckPolicy, ConsumerConfig, Header
from nats.js.errors import FetchDisconnectedError

from agent_xt_common.events import ContractError, Event, event_from_bytes
from agent_xt_common.subjects import SubjectError, run_and_agent
from agent_xt_server.runs import EventRefusedError, StoredEvent

_CONSUMER = "server"
# After this time in seconds an event that was not confirmed comes again.
_CONFIRM_WITHIN = 10.0

_log = logging.getLogger(__name__)

AddEvent = Callable[[Event], Awaitable[int | None]]
OnStored = Callable[[StoredEvent], Awaitable[None]]


class Intake:
    """Store each event of the stream once and in order.

    ``add_event`` stores an event and returns its position, or ``None`` when
    it is known. ``on_stored`` is called after each event that is new.

    One request for a message waits ``fetch_timeout`` seconds. The loop looks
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
        fetch_timeout: float = 1.0,
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._add_event = add_event
        self._on_stored = on_stored
        self._retry_after = retry_after
        self._fetch_timeout = fetch_timeout

    async def run(self, stream: str, stop: asyncio.Event) -> None:
        """Take events until ``stop`` is set."""
        subscription = await self._client.jetstream().pull_subscribe(
            "",
            durable=_CONSUMER,
            stream=stream,
            # One message at a time. An event that has to wait holds back
            # the later ones, so the order stays.
            config=ConsumerConfig(
                ack_policy=AckPolicy.EXPLICIT,
                ack_wait=_CONFIRM_WITHIN,
                max_ack_pending=1,
            ),
        )
        try:
            await self._take_until(stop, subscription)
        finally:
            # The last request may still be open at NATS. An event that goes
            # there would be missing until the time to confirm it is over.
            with suppress(NatsError):
                await subscription.unsubscribe()
                await self._client.flush()

    async def _take_until(
        self, stop: asyncio.Event, subscription: JetStreamContext.PullSubscription
    ) -> None:
        while not stop.is_set():
            try:
                (message,) = await subscription.fetch(1, timeout=self._fetch_timeout)
                await self._take(message)
            except FetchDisconnectedError:
                await asyncio.sleep(self._retry_after)
            except TimeoutError:
                continue  # The stream holds nothing new.
            except NatsError as error:
                # A message that was not confirmed comes again.
                _log.warning("The intake lost NATS: %s", type(error).__name__)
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
        return str(UUID((message.headers or {}).get(Header.MSG_ID, "")))
    except ValueError:
        return "unknown"

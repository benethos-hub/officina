"""Ask a consumer of JetStream for its messages, one at a time.

``fetch`` of nats-py is not used on purpose. It takes a message with a
header named ``Status`` for an answer of NATS itself, and a worker chooses
the headers of its events. One such event would hold up all others.
"""

from __future__ import annotations

import json
import logging
from contextlib import suppress

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.aio.subscription import Subscription
from nats.errors import Error as NatsError
from nats.js.api import AckPolicy, ConsumerConfig, Header

# After this time in seconds a message that was not confirmed comes again.
_CONFIRM_WITHIN = 10.0
# How much longer than NATS the server waits for an answer, in seconds.
_GRACE = 1.0
# NATS says that a request ended without a message.
_NOTHING_NEW = "408"

_log = logging.getLogger(__name__)


class NoMessagesError(Exception):
    """NATS answered a request for a message with an unexpected status."""


def is_from_stream(message: Msg) -> bool:
    """Say whether a message comes from the stream, not from NATS itself.

    JetStream names the subject for the confirmation as the reply. A worker
    has no part in it, unlike the headers. An answer of NATS has no reply.
    """
    return message.reply.startswith("$JS.ACK.")


class Consumer:
    """A consumer that keeps its place in the stream across a restart."""

    def __init__(self, client: Client, stream: str, name: str) -> None:
        self._client = client
        self._stream = stream
        self._name = name
        self._inbox = client.new_inbox()
        self._answers: Subscription | None = None

    async def open(self) -> None:
        """Create the consumer when it is missing and listen for messages."""
        await self._client.jetstream().add_consumer(
            self._stream,
            ConsumerConfig(
                durable_name=self._name,
                ack_policy=AckPolicy.EXPLICIT,
                ack_wait=_CONFIRM_WITHIN,
                # One message at a time. A message that has to wait holds
                # back the later ones, so the order stays.
                max_ack_pending=1,
            ),
        )
        self._answers = await self._client.subscribe(self._inbox)

    async def next(self, wait: float) -> Msg | None:
        """Return the next message, or ``None`` when none comes in time."""
        if self._answers is None:
            raise RuntimeError("the consumer is not open")
        await self._client.publish(
            f"$JS.API.CONSUMER.MSG.NEXT.{self._stream}.{self._name}",
            json.dumps({"batch": 1, "expires": int(wait * 1_000_000_000)}).encode(),
            reply=self._inbox,
        )
        try:
            message = await self._answers.next_msg(timeout=wait + _GRACE)
        except TimeoutError:
            return None
        if is_from_stream(message):
            return message
        status = (message.headers or {}).get(Header.STATUS)
        if status == _NOTHING_NEW:
            return None
        raise NoMessagesError(f"status {status}")

    async def close(self) -> None:
        """Stop listening.

        The last request may still be open at NATS. A message that goes
        there would be missing until the time to confirm it is over.
        """
        if self._answers is not None:
            with suppress(NatsError):
                await self._answers.unsubscribe()
                # The client can send the first round trip before that.
                await self._client.flush()
                await self._client.flush()

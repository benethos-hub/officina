"""The stream of tasks. It works as a queue that all workers share."""

from __future__ import annotations

import logging
from uuid import UUID

from nats.aio.client import Client
from nats.errors import Error as NatsError
from nats.js.api import (
    AckPolicy,
    ConsumerConfig,
    RetentionPolicy,
    StorageType,
    StreamConfig,
)

from benethos_officina_common.messages import to_bytes
from benethos_officina_common.messaging.events import ID_HEADER
from benethos_officina_common.messaging.subjects import (
    TASK_CONSUMER,
    agent_stopped,
    all_tasks,
    tasks_of_pool,
    tasks_stream,
)
from benethos_officina_common.messaging.turns import AnyTask
from benethos_officina_server.data.messaging.stream import (
    DUPLICATE_WINDOW,
    create_when_missing,
)

# How long NATS may take to say how many tasks there are, in seconds.
_ANSWERS_WITHIN = 2.0

_log = logging.getLogger(__name__)


class TaskQueue:
    """Keeps each task until a worker has confirmed it."""

    def __init__(self, client: Client, prefix: str) -> None:
        self._client = client
        self._prefix = prefix

    async def open(self, confirm_within: float) -> bool:
        """Create the stream and the consumer of the workers when missing.

        Return whether the stream never held a task. What was handed over before is
        lost then.

        A task that is not confirmed or reported as in progress for
        ``confirm_within`` seconds goes to another worker.
        """
        name = tasks_stream(self._prefix)
        there = await create_when_missing(
            self._client,
            StreamConfig(
                name=name,
                subjects=[all_tasks(self._prefix)],
                storage=StorageType.FILE,
                # A confirmed task is removed. No limit drops another one.
                retention=RetentionPolicy.WORK_QUEUE,
                duplicate_window=DUPLICATE_WINDOW,
            ),
        )
        # An existing consumer takes over a new time.
        await self._client.jetstream().add_consumer(
            name,
            ConsumerConfig(
                durable_name=TASK_CONSUMER,
                filter_subject=tasks_of_pool(prefix=self._prefix),
                ack_policy=AckPolicy.EXPLICIT,
                ack_wait=confirm_within,
            ),
        )
        # A server that ended right after it made the stream leaves it like this too.
        return there is None or there.state.last_seq == 0

    async def publish(self, task: AnyTask) -> None:
        """Hand over a task and wait until it is stored.

        The same task is stored once when it comes again soon.
        """
        await self._client.jetstream().publish(
            tasks_of_pool(prefix=self._prefix),
            to_bytes(task),
            headers={ID_HEADER: str(task.id)},
        )

    async def tell_stopped(self, agent_id: UUID) -> None:
        """Tell the worker that has an agent that it was stopped.

        Nothing keeps this message. While NATS is away it can be lost.
        """
        try:
            await self._client.publish(agent_stopped(agent_id, self._prefix))
        except NatsError as error:
            name = type(error).__name__
            _log.warning("The stop of agent %s was not told: %s", agent_id, name)

    async def load(self) -> tuple[int, int] | None:
        """Return how many tasks wait for a worker and how many are at work.

        Return ``None`` when NATS does not answer.
        """
        jetstream = self._client.jetstream(timeout=_ANSWERS_WITHIN)
        try:
            told = await jetstream.consumer_info(
                tasks_stream(self._prefix), TASK_CONSUMER
            )
        except (NatsError, TimeoutError):
            return None
        return told.num_pending or 0, told.num_ack_pending or 0

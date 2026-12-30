"""The stream of tasks. It works as a queue that all workers share."""

from __future__ import annotations

from nats.aio.client import Client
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
    all_tasks,
    tasks_of_pool,
    tasks_stream,
)
from benethos_officina_common.messaging.turns import AnyTask
from benethos_officina_server.data.messaging.stream import (
    DUPLICATE_WINDOW,
    create_when_missing,
)


class TaskQueue:
    """Keeps each task until a worker has confirmed it."""

    def __init__(self, client: Client, prefix: str) -> None:
        self._client = client
        self._prefix = prefix

    async def open(self, confirm_within: float) -> None:
        """Create the stream and the consumer of the workers when missing.

        A task that is not confirmed or reported as in progress for
        ``confirm_within`` seconds goes to another worker.
        """
        name = tasks_stream(self._prefix)
        await create_when_missing(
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

    async def publish(self, task: AnyTask) -> None:
        """Hand over a task and wait until it is stored.

        The same task is stored once when it comes again soon.
        """
        await self._client.jetstream().publish(
            tasks_of_pool(prefix=self._prefix),
            to_bytes(task),
            headers={ID_HEADER: str(task.id)},
        )

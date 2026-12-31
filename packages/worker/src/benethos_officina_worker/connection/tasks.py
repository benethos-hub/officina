"""Take tasks from the queue of the server."""

from __future__ import annotations

import logging

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import Error as NatsError
from nats.js.client import JetStreamContext

from benethos_officina_common.messages import ContractError, answer_from_bytes
from benethos_officina_common.messaging import subjects
from benethos_officina_common.messaging.turns import ANY_TASK, AnyTask
from benethos_officina_worker.connection.errors import broken

_log = logging.getLogger(__name__)


class TakenTask:
    """A task that this worker holds until it confirms it or gives it back."""

    def __init__(
        self, task: AnyTask, message: Msg, client: Client, timeout: float
    ) -> None:
        self.task = task
        self._message = message
        self._client = client
        self._timeout = timeout

    @property
    def attempt(self) -> int:
        """How often the task was handed to a worker, this time included."""
        return self._message.metadata.num_delivered or 1

    async def in_progress(self) -> None:
        """Say that the worker still works on the task."""
        try:
            await self._message.in_progress()
        except NatsError as error:
            raise broken(error) from None

    async def confirm(self) -> None:
        """Say that the task is done. It does not come again."""
        try:
            await self._message.ack_sync(self._timeout)
        except (NatsError, TimeoutError) as error:
            raise broken(error) from None

    async def give_back(self) -> None:
        """Let another worker have the task at once."""
        try:
            await self._message.nak()
            await self._client.flush()
        except (NatsError, TimeoutError) as error:
            raise broken(error) from None


class Tasks:
    """The queue of the tasks, from which a worker pulls."""

    def __init__(self, client: Client, prefix: str, timeout: float) -> None:
        self._client = client
        self._prefix = prefix
        self._timeout = timeout
        self._tasks: JetStreamContext.PullSubscription | None = None

    async def next(self, wait: float) -> TakenTask | None:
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
            raise broken(error) from None
        try:
            task = answer_from_bytes(ANY_TASK, message.data)
        except ContractError:
            _log.warning("A task does not follow the contract and is dropped.")
            try:
                await message.term()
            except NatsError as error:
                raise broken(error) from None
            return None
        return TakenTask(task, message, self._client, self._timeout)

"""The stream of tasks hands each task to one worker until it is confirmed."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from uuid import uuid4

import nats
import pytest
from nats.aio.client import Client
from nats.js.client import JetStreamContext

from benethos_officina_common.messages import from_bytes
from benethos_officina_common.messaging.subjects import (
    TASK_CONSUMER,
    agent_stopped,
    tasks_stream,
)
from benethos_officina_common.messaging.turns import Task
from benethos_officina_server.data.messaging.connection import connect
from benethos_officina_server.data.messaging.queue import TaskQueue

Pull = JetStreamContext.PullSubscription


@pytest.fixture
async def queue(nats_client: Client, subject_prefix: str) -> TaskQueue:
    queue = TaskQueue(nats_client, subject_prefix)
    # A busy machine loses no task to the other worker meanwhile.
    await queue.open(confirm_within=30)
    return queue


@pytest.fixture
async def worker_client(
    nats_address: str, nats_worker: tuple[str, str]
) -> AsyncIterator[Client]:
    user, password = nats_worker
    client = await nats.connect(nats_address, user=user, password=password)
    yield client
    await client.close()


@pytest.fixture
async def workers(
    queue: TaskQueue,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
) -> AsyncIterator[list[Pull]]:
    """Two workers that ask for tasks, each with its own connection."""
    user, password = nats_worker
    clients = [
        await nats.connect(nats_address, user=user, password=password) for _ in range(2)
    ]
    yield [
        await client.jetstream().pull_subscribe_bind(
            TASK_CONSUMER, tasks_stream(subject_prefix)
        )
        for client in clients
    ]
    for client in clients:
        await client.close()


def _task() -> Task:
    return Task(
        id=uuid4(), run_id=uuid4(), agent_id=uuid4(), source=None, workplace=None
    )


async def test_each_task_goes_to_one_worker(
    queue: TaskQueue, workers: list[Pull], nats_client: Client, subject_prefix: str
) -> None:
    tasks = [_task(), _task()]
    for task in tasks:
        await queue.publish(task)
    taken = [(await worker.fetch(1, timeout=30))[0] for worker in workers]
    assert [from_bytes(Task, message.data) for message in taken] == tasks
    for message in taken:
        await message.ack_sync()
    stream = tasks_stream(subject_prefix)
    info = await nats_client.jetstream().stream_info(stream)
    assert info.state.messages == 0


async def test_the_worker_of_an_agent_hears_that_it_was_stopped(
    queue: TaskQueue, worker_client: Client, subject_prefix: str
) -> None:
    stopped, other = uuid4(), uuid4()
    listening = await worker_client.subscribe(agent_stopped(stopped, subject_prefix))
    await worker_client.flush()
    for agent_id in (other, stopped):
        await queue.tell_stopped(agent_id)
    message = await listening.next_msg(timeout=30)
    assert message.subject == agent_stopped(stopped, subject_prefix)
    assert message.data == b""


async def test_a_stop_that_cannot_be_told_does_no_harm(
    nats_address: str, nats_server: tuple[str, str], subject_prefix: str
) -> None:
    user, password = nats_server
    client = await nats.connect(nats_address, user=user, password=password)
    await client.close()
    await TaskQueue(client, subject_prefix).tell_stopped(uuid4())


async def test_a_task_that_is_not_confirmed_goes_to_another_worker(
    queue: TaskQueue, workers: list[Pull]
) -> None:
    within = 3
    await queue.open(confirm_within=within)
    task = _task()
    await queue.publish(task)
    (first,) = await workers[0].fetch(1, timeout=30)
    await asyncio.sleep(0.5)
    told = time.monotonic()
    await first.in_progress()
    (second,) = await workers[1].fetch(1, timeout=30)
    assert from_bytes(Task, second.data) == task
    # The time counts from the report and not from when the first worker took the task.
    # A busy machine makes this later and never earlier.
    assert time.monotonic() - told > within - 0.1


async def test_a_task_that_is_published_again_is_stored_once(
    queue: TaskQueue, nats_client: Client, subject_prefix: str
) -> None:
    task = _task()
    await queue.publish(task)
    await queue.publish(task)
    stream = tasks_stream(subject_prefix)
    info = await nats_client.jetstream().stream_info(stream)
    assert info.state.messages == 1


async def test_a_second_start_keeps_the_tasks_and_takes_a_new_time(
    queue: TaskQueue, nats_client: Client, subject_prefix: str
) -> None:
    await queue.publish(_task())
    await queue.open(confirm_within=7)
    stream = tasks_stream(subject_prefix)
    info = await nats_client.jetstream().consumer_info(stream, TASK_CONSUMER)
    assert info.config.ack_wait == 7
    assert info.num_pending == 1


async def test_a_queue_says_that_it_never_held_a_task(
    nats_client: Client, subject_prefix: str
) -> None:
    queue = TaskQueue(nats_client, subject_prefix)
    # The second time the server ended before it published anything.
    assert await queue.open(confirm_within=1)
    assert await queue.open(confirm_within=1)
    await queue.publish(_task())
    assert not await queue.open(confirm_within=1)
    await nats_client.jetstream().purge_stream(tasks_stream(subject_prefix))
    # The tasks were taken. None is lost.
    assert not await queue.open(confirm_within=1)


async def _comes_to_say(queue: TaskQueue, load: tuple[int, int]) -> None:
    """Wait until the queue says this.

    NATS can count a task a moment after it said that it stored it.
    """
    end = time.monotonic() + 10
    while (said := await queue.load()) != load and time.monotonic() < end:
        await asyncio.sleep(0.05)
    assert said == load


async def test_the_queue_says_how_many_tasks_there_are(
    queue: TaskQueue, workers: list[Pull]
) -> None:
    assert await queue.load() == (0, 0)
    for _ in range(3):
        await queue.publish(_task())
    await _comes_to_say(queue, (3, 0))
    (taken,) = await workers[0].fetch(1, timeout=30)
    await _comes_to_say(queue, (2, 1))
    await taken.ack_sync()
    await _comes_to_say(queue, (2, 0))


async def test_a_queue_that_cannot_be_asked_says_nothing(
    nats_address: str, nats_server: tuple[str, str], subject_prefix: str
) -> None:
    async with connect(nats_address, *nats_server) as client:
        queue = TaskQueue(client, subject_prefix)
        # Nobody has opened it.
        assert await queue.load() is None
        await queue.open(confirm_within=1)
        assert await queue.load() == (0, 0)
        await client.jetstream().delete_stream(tasks_stream(subject_prefix))
    # The connection is closed.
    assert await queue.load() is None

"""A worker asks the server, again while it is away, or gets one sentence."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from nats.aio.client import Client
from nats.aio.msg import Msg
from pydantic import BaseModel

from benethos_officina_common.messages import Refused, TurnOver, from_bytes, to_bytes
from benethos_officina_common.messaging import subjects
from benethos_officina_common.messaging.files import FileSaved, ReportFile
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import (
    AddStep,
    BeginTurn,
    FindPage,
    NothingToDo,
    PageLookedUp,
    ReadSteps,
    Step,
    StepsPage,
    StepStored,
    Task,
)
from benethos_officina_worker.connection.opening import WorkerConnection, connect
from benethos_officina_worker.shared.errors import ServerConnectionError, TurnOverError
from given_messages import given

BEGIN = BeginTurn(
    id=uuid4(),
    task=Task(
        id=uuid4(), run_id=uuid4(), agent_id=uuid4(), source=None, workplace=None
    ),
)
ADD = given(
    AddStep,
    agent_id=uuid4(),
    turn=1,
    step=given(Step, number=1, message=b"\x00"),
    takes=(),
)


async def _answer(
    server: Client, subject: str, *answers: BaseModel | bytes | None
) -> list[bytes]:
    """Give one answer after another. ``None`` stays silent."""
    asked: list[bytes] = []
    remaining = list(answers)

    async def respond(message: Msg) -> None:
        asked.append(message.data)
        answer = remaining.pop(0)
        if answer is not None:
            data = answer if isinstance(answer, bytes) else to_bytes(answer)
            await message.respond(data)

    await server.subscribe(subject, cb=respond)
    # The client can send the first round trip before the subscription.
    await server.flush()
    await server.flush()
    return asked


async def test_the_answers_of_the_server_come_back(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    page = StepsPage(steps=(ADD.step,))
    asked = await _answer(server, subjects.begin_turn(subject_prefix), NothingToDo())
    await _answer(
        server,
        subjects.add_step(subject_prefix),
        given(StepStored, messages=()),
        TurnOver(),
    )
    await _answer(server, subjects.read_steps(subject_prefix), page)
    assert await worker.begin_turn(BEGIN) == NothingToDo()
    assert from_bytes(BeginTurn, asked[0]) == BEGIN
    await worker.add_step(ADD)
    with pytest.raises(TurnOverError):
        await worker.add_step(ADD)
    assert await worker.read_steps(ReadSteps(agent_id=uuid4(), after=0)) == page


async def test_the_server_says_whether_a_run_found_a_page(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    answers = [PageLookedUp(found=True), PageLookedUp(found=False), TurnOver()]
    await _answer(server, subjects.find_page(subject_prefix), *answers)
    asked = FindPage(agent_id=uuid4(), turn=1, address="https://pages.example/one")
    assert await worker.find_page(asked)
    assert not await worker.find_page(asked)
    with pytest.raises(TurnOverError):
        await worker.find_page(asked)


async def test_the_server_takes_the_report_of_a_file_or_not(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    refused = NotAllowed(reason="That is too much.")
    answers = [FileSaved(version=2), refused, TurnOver()]
    asked = await _answer(server, subjects.report_file(subject_prefix), *answers)
    report = ReportFile(agent_id=uuid4(), turn=1, name="a.txt", version=2, size=3)
    assert await worker.report_file(report) == FileSaved(version=2)
    assert from_bytes(ReportFile, asked[0]) == report
    assert await worker.report_file(report) == refused
    with pytest.raises(TurnOverError):
        await worker.report_file(report)


@pytest.mark.parametrize(
    ("answer", "sentence"),
    [
        (Refused(reason="Not now."), "The server refused: Not now."),
        (b"{}", "is not valid"),
        (None, "did not answer in time"),
    ],
    ids=["refused", "broken", "silent"],
)
async def test_an_answer_that_is_no_help_ends_in_one_sentence(
    answer: BaseModel | bytes | None,
    sentence: str,
    nats_address: str,
    nats_worker: tuple[str, str],
    server: Client,
    subject_prefix: str,
) -> None:
    await _answer(server, subjects.begin_turn(subject_prefix), answer)
    # A silent server is waited for to the end, so the wait is not long for it.
    wait = 5 if answer is None else 30
    async with connect(
        nats_address, *nats_worker, subject_prefix, timeout=wait, patience=0
    ) as worker:
        with pytest.raises(ServerConnectionError, match=sentence):
            await worker.begin_turn(BEGIN)


async def test_no_server_at_all_ends_in_one_sentence(worker: WorkerConnection) -> None:
    with pytest.raises(ServerConnectionError, match="No server answers"):
        await worker.begin_turn(BEGIN)


async def test_a_worker_asks_again_while_the_server_is_away(
    nats_address: str,
    nats_worker: tuple[str, str],
    server: Client,
    subject_prefix: str,
) -> None:
    async with connect(
        nats_address, *nats_worker, subject_prefix, timeout=2, patience=30
    ) as worker:
        asking = asyncio.create_task(worker.begin_turn(BEGIN))
        await asyncio.sleep(0.15)  # Nobody listens yet.
        # The first question gets no answer. A slow machine can need more than two.
        answers = [None, *[NothingToDo()] * 9]
        asked = await _answer(server, subjects.begin_turn(subject_prefix), *answers)
        assert await asking == NothingToDo()
    # The same request each time, so the server can tell.
    assert len(asked) >= 2
    assert set(asked) == {asked[0]}


async def test_a_task_is_taken_once_and_comes_again_when_it_is_given_back(
    worker: WorkerConnection, server: Client, tasks: str, subject_prefix: str
) -> None:
    subject = subjects.tasks_for_workers(subject_prefix)
    await server.jetstream().publish(subject, b"no task")
    await server.jetstream().publish(subject, to_bytes(BEGIN.task))
    assert await worker.next_task(1) is None  # The broken one is dropped.

    taken = await worker.next_task(1)
    assert taken is not None
    assert taken.task == BEGIN.task
    await taken.in_progress()
    assert await worker.next_task(0.1) is None
    await taken.give_back()
    again = await worker.next_task(1)
    assert again is not None
    await again.confirm()
    info = await server.jetstream().stream_info(tasks)
    assert info.state.messages == 0


async def test_a_queue_that_is_not_there_ends_in_one_sentence(
    worker: WorkerConnection,
) -> None:
    with pytest.raises(ServerConnectionError):
        await worker.next_task(0.2)

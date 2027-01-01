"""A run survives a worker or a server that goes away in the middle of it."""

from __future__ import annotations

import asyncio
import signal
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, suppress
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import psycopg
import pytest
from pydantic_ai.exceptions import (
    ModelHTTPError,
    ModelRateLimitError,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.events import Event
from benethos_officina_common.messaging.giving_back import EventsOnTheWay, GiveTurnBack
from benethos_officina_common.messaging.turns import (
    AnyTask,
    BeginTurn,
    Briefing,
    RemoveReadingCopy,
    Task,
)
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.connection.tasks import TakenTask
from own_process import begin_process

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
TasksLeft = Callable[[], Awaitable[list[AnyTask]]]

# Reads the file and then thinks for ever.
STUCK_WORKER = """
import asyncio, sys
from pydantic_ai.exceptions import ModelHTTPError, ModelServerError
from pydantic_ai.messages import ModelResponse, ToolCallPart
from benethos_officina_worker.command import main
from one_part import InOnePart

async def answer(messages, info):
    if len(messages) > 1:
        await asyncio.sleep(600)
    return ModelResponse([ToolCallPart("read_file", {"path": "notes.txt"})])

sys.exit(main(build_model=lambda name, settings: InOnePart(answer)))
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    repository = tmp_path / "repositories" / "notes"
    repository.mkdir(parents=True)
    (repository / "notes.txt").write_text("three words here")
    return repository


class Behind:
    """A server that reads chosen events late, and what it is asked meanwhile."""

    def __init__(self) -> None:
        self.holds: Callable[[Event], bool] = lambda _: False
        self.gate = asyncio.Event()
        self.held = 0
        # The numbers with which a turn was given back, and after how many of them the
        # server catches up.
        self.asked: list[int | None] = []
        self.catches_up_at: int | None = None


@pytest.fixture
def behind(monkeypatch: pytest.MonkeyPatch) -> Behind:
    """Come before the server in a test, since that takes its functions at the start."""
    behind = Behind()
    take, give_back = Events.take, Turns.give_back

    async def take_later(self: Events, event: Event) -> None:
        if behind.holds(event):
            behind.held += 1
            # A test that failed does not hold the server up for good.
            with suppress(TimeoutError):
                await asyncio.wait_for(behind.gate.wait(), 30)
        await take(self, event)

    async def note(self: Turns, request: GiveTurnBack) -> TurnOver | EventsOnTheWay:
        behind.asked.append(request.last_seq)
        if len(behind.asked) == behind.catches_up_at:
            behind.gate.set()
        return await give_back(self, request)

    monkeypatch.setattr(Events, "take", take_later)
    monkeypatch.setattr(Turns, "give_back", note)
    return behind


def _reads_and_answers(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
    last = messages[-1].parts[-1]
    if isinstance(last, ToolReturnPart):
        return ModelResponse([TextPart(f"It says: {last.content}")])
    return ModelResponse([ToolCallPart("read_file", {"path": "notes.txt"})])


async def _events(api: httpx.AsyncClient, run_id: str) -> list[dict[str, Any]]:
    answer = await api.get(f"/api/runs/{run_id}/events")
    return list(answer.json())


async def _wait_for(api: httpx.AsyncClient, run_id: str, kind: str, count: int) -> None:
    """Wait until a run has a number of events of a kind."""
    # A process of its own starts slowly while all the checks run.
    async with asyncio.timeout(90):
        while True:
            events = await _events(api, run_id)
            if [event["kind"] for event in events].count(kind) >= count:
                return
            await asyncio.sleep(0.02)


def _work_on(folder: Path) -> tuple[str, ...]:
    """Return the arguments of a worker that has the repository in ``folder``."""
    apart = folder.parent.parent
    (apart / "copies").mkdir(exist_ok=True)
    return (
        "work",
        *("--repositories", str(folder.parent), "--copies", str(apart / "copies")),
    )


def _stuck_worker(folder: Path) -> subprocess.Popen[str]:
    windows = sys.platform == "win32"
    # A process group of its own, so a signal reaches this process only.
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0
    return begin_process(
        STUCK_WORKER, *_work_on(folder), text=True, creationflags=flags
    )


@pytest.mark.confirm_within(5)
async def test_another_worker_goes_on_when_one_is_killed(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    run_id = await begin_on(folder, "Read notes.txt.")
    process = _stuck_worker(folder)
    try:
        await _wait_for(api, run_id, "model_requested", 2)
    finally:
        process.kill()
        process.communicate()
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_finished", 1)

    events = await _events(api, run_id)
    assert [(event["turn"], event["kind"]) for event in events] == [
        (1, "agent_started"),
        (1, "model_requested"),
        (1, "model_responded"),
        (1, "tool_called"),
        (1, "tool_returned"),
        (1, "model_requested"),
        (2, "agent_went_on"),
        # The file was read before and is not read again.
        (2, "model_requested"),
        (2, "model_responded"),
        (2, "agent_finished"),
    ]
    assert events[6]["data"]["reason"] == "worker_lost"
    assert events[-1]["data"]["result"]["text"] == "It says: 1\tthree words here"
    assert events[-1]["data"]["requests"] == 2
    assert [event["seq"] for event in events] == list(range(1, 11))


async def test_a_worker_that_is_told_to_stop_gives_its_task_back(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    run_id = await begin_on(folder, "Read notes.txt.")
    process = _stuck_worker(folder)
    windows = sys.platform == "win32"
    try:
        await _wait_for(api, run_id, "model_requested", 2)
        process.send_signal(signal.CTRL_BREAK_EVENT if windows else signal.SIGTERM)
        _, log = await asyncio.to_thread(process.communicate, timeout=60)
    finally:
        process.kill()
        process.communicate()
    assert process.returncode == 0, log
    assert "goes to another worker" in log
    assert "counts as lost" not in log
    assert "Traceback" not in log
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_finished", 1)
    events = await _events(api, run_id)
    (went_on,) = [one for one in events if one["kind"] == "agent_went_on"]
    assert went_on["data"]["reason"] == "worker_stopped"


async def _thinks_for_ever(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
    await asyncio.sleep(600)
    raise AssertionError


@pytest.mark.confirm_within(6)
async def test_a_worker_keeps_its_task_while_it_waits_for_a_provider(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    asked: list[float] = []

    async def away_once(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        asked.append(time.monotonic())
        if len(asked) == 1:
            # One wait that is longer than a task may stay without a sign of its
            # worker. The signs come every two seconds, so a busy machine can hold
            # the process up for four.
            raise ModelHTTPError.for_category(
                ModelRateLimitError, status_code=429, model_name="small", retry_after=7
            )
        return _reads_and_answers(messages, info)

    run_id = await begin_on(folder, "Read notes.txt.")
    # The second worker would get the task as soon as the first one let it go.
    async with run_worker(away_once, folder), run_worker(away_once, folder):
        await _wait_for(api, run_id, "agent_finished", 1)
    assert asked[1] - asked[0] > 6.5
    events = await _events(api, run_id)
    assert {event["turn"] for event in events} == {1}


async def test_a_worker_lets_go_of_an_agent_at_once_when_it_is_stopped(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    folder: Path,
    begin_on: BeginOn,
    tasks_left: TasksLeft,
    caplog: pytest.LogCaptureFixture,
) -> None:
    called_off = []

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if "for ever" not in str(messages):
            return _reads_and_answers(messages, info)
        try:
            return await _thinks_for_ever(messages, info)
        except asyncio.CancelledError:
            called_off.append(True)
            raise

    first = await begin_on(folder, "Think for ever.")
    with caplog.at_level("INFO", "benethos_officina_worker"):
        async with run_worker(answer, folder):
            await _wait_for(api, first, "model_requested", 1)
            assert (await api.post(f"/api/runs/{first}/stop")).is_success
            # The same worker is free for the next run.
            second = await begin_on(folder, "Read notes.txt.")
            async with asyncio.timeout(20):
                await _wait_for(api, second, "agent_finished", 1)
    assert called_off == [True]
    assert "was stopped." in caplog.text
    # The task is confirmed and does not come again.
    assert not [one for one in await tasks_left() if isinstance(one, Task)]
    assert "needs no turn any more" not in caplog.text
    assert "goes to another worker" not in caplog.text


async def test_three_clean_stops_in_a_row_do_not_fail_the_agent(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    run_id = await begin_on(folder, "Read notes.txt.")
    for turn in (1, 2, 3):
        # The end of the block tells the worker to stop.
        async with run_worker(_thinks_for_ever, folder):
            await _wait_for(api, run_id, "model_requested", turn)
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_finished", 1)
    events = await _events(api, run_id)
    reasons = [
        one["data"]["reason"] for one in events if one["kind"] == "agent_went_on"
    ]
    assert reasons == ["worker_stopped"] * 3


async def test_a_worker_that_stops_after_the_last_event_gives_nothing_back(
    behind: Behind,
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    begin_on: BeginOn,
) -> None:
    """The task is done then and never comes again. A turn given back would wait on."""
    behind.holds = lambda event: event.kind == "agent_finished"
    arrived, confirm = asyncio.Event(), TakenTask.confirm

    async def slowly(self: TakenTask) -> None:
        await confirm(self)
        # NATS has the word, and its answer is on the way.
        arrived.set()
        await asyncio.sleep(0.2)

    monkeypatch.setattr(TakenTask, "confirm", slowly)
    run_id = await begin_on(folder, "Read notes.txt.")
    async with asyncio.timeout(20), run_worker(_reads_and_answers, folder):
        await arrived.wait()
    async with asyncio.timeout(10):
        while not behind.held:
            await asyncio.sleep(0.01)
    assert (behind.held, behind.asked) == (1, [])
    behind.gate.set()
    await _wait_for(api, run_id, "agent_finished", 1)


@pytest.mark.parametrize("in_time", [True, False])
async def test_a_turn_is_given_back_once_its_events_are_read(
    in_time: bool,
    behind: Behind,
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    begin_on: BeginOn,
) -> None:
    """A server can be behind. The page of the run would lack what it drops."""
    behind.holds = lambda event: event.turn == 1
    behind.catches_up_at = 3 if in_time else None
    # Where the events arrive the worker does not wait to the end, and a busy machine
    # is slow to ask three times. Where they do not arrive it does wait to the end.
    within = 30.0 if in_time else 5.0
    monkeypatch.setattr("benethos_officina_worker.turns.worker._EVENTS_WITHIN", within)
    # The whole of giving a turn back has a limit too.
    monkeypatch.setattr("benethos_officina_worker.turns.worker._GIVE_BACK_WITHIN", 60.0)
    begun = asyncio.Event()

    async def thinks(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) > 1:
            begun.set()
            await asyncio.sleep(600)
        return _reads_and_answers(messages, info)

    run_id = await begin_on(folder, "Read notes.txt.")
    async with asyncio.timeout(60), run_worker(thinks, folder):
        await begun.wait()
    # The newest event of the turn is the second request to the model.
    assert behind.asked[:3] == [6, 6, 6]
    assert (behind.asked[-1] is None) == (not in_time)
    assert ("Not every event reached" in caplog.text) == (not in_time)
    behind.gate.set()
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_finished", 1)
    kinds = [(one["turn"], one["kind"]) for one in await _events(api, run_id)]
    first = [
        *("agent_started", "model_requested", "model_responded"),
        *("tool_called", "tool_returned", "model_requested"),
    ]
    assert [kind for turn, kind in kinds if turn == 1] == (first if in_time else [])
    assert kinds[-1] == (2, "agent_finished")


async def test_a_worker_stops_soon_while_the_server_is_away(
    whole_server: Any,
    run_worker: RunWorker,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    begin_on: BeginOn,
) -> None:
    monkeypatch.setattr("benethos_officina_worker.turns.worker._GIVE_BACK_WITHIN", 0.2)
    api = whole_server.api
    run_id = await begin_on(folder, "Read notes.txt.")
    async with asyncio.timeout(10), run_worker(_thinks_for_ever, folder):
        await _wait_for(api, run_id, "model_requested", 1)
        await whole_server.stop()
    assert "counts as lost" in caplog.text
    await whole_server.start()
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_finished", 1)
    reasons = [
        one["data"]["reason"]
        for one in await _events(api, run_id)
        if one["kind"] == "agent_went_on"
    ]
    assert reasons == ["worker_lost"]


@pytest.mark.confirm_within(5)
async def test_a_run_goes_on_when_the_server_restarts(
    whole_server: Any,
    worker: WorkerConnection,
    run_worker: RunWorker,
    folder: Path,
    begin_on: BeginOn,
) -> None:
    api = whole_server.api
    thinking, answer_now = asyncio.Event(), asyncio.Event()

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) > 1:
            thinking.set()
            await answer_now.wait()
        return _reads_and_answers(messages, info)

    run_id = await begin_on(folder, "Read notes.txt.")
    async with run_worker(answer, folder):
        async with asyncio.timeout(30):
            await thinking.wait()
        await whole_server.stop()
        answer_now.set()
        # Longer than a task may stay silent. Another worker does not get it.
        assert await worker.next_task(6) is None
        await whole_server.start()
        await _wait_for(api, run_id, "agent_finished", 1)
    events = await _events(api, run_id)
    assert {event["turn"] for event in events} == {1}
    assert [event["seq"] for event in events] == list(range(1, 9))


async def test_a_task_that_comes_three_times_without_an_end_fails_its_agent(
    api: httpx.AsyncClient,
    worker: WorkerConnection,
    run_worker: RunWorker,
    folder: Path,
    begin_on: BeginOn,
) -> None:
    run_id = await begin_on(folder, "Read notes.txt.")
    for turn in (1, 2, 3):
        taken = await worker.next_task(5)
        assert taken is not None
        briefing = await worker.begin_turn(BeginTurn(id=uuid4(), task=taken.task))
        assert isinstance(briefing, Briefing)
        assert briefing.turn == turn
        await taken.give_back()
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_failed", 1)
    assert (await api.get(f"/api/runs/{run_id}")).json()["state"] == "failed"
    (failed,) = await _events(api, run_id)
    assert failed["data"]["error"] == "WorkerLost"


def _away() -> ModelHTTPError:
    """Return the error of a provider that answers no request for an hour."""
    return ModelHTTPError.for_category(
        # So long no worker waits. The pause begins at once.
        ModelRateLimitError,
        status_code=429,
        model_name="small",
        retry_after=3600,
    )


async def test_an_agent_pauses_without_its_provider_and_goes_on_when_asked(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    errors = [_away()]

    def answers(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) > 1 and errors:
            raise errors.pop()
        return _reads_and_answers(messages, info)

    run_id = await begin_on(folder, "Read notes.txt.")
    async with run_worker(answers, folder):
        await _wait_for(api, run_id, "agent_paused", 1)
        assert (await api.get(f"/api/runs/{run_id}")).json()["state"] == "running"
        (agent,) = (await api.get(f"/api/runs/{run_id}/agents")).json()
        assert agent["state"] == "paused"
        answer = await api.post(f"/api/agents/{agent['id']}/go-on")
        assert answer.status_code == 204
        await _wait_for(api, run_id, "agent_finished", 1)
    events = await _events(api, run_id)
    (went_on,) = [one for one in events if one["kind"] == "agent_went_on"]
    assert went_on["data"]["reason"] == "pause_over"
    assert [one["kind"] for one in events].count("tool_called") == 1


@pytest.mark.parametrize("by_person", [True, False])
async def test_a_pause_outlasts_a_restart_of_the_server(
    by_person: bool,
    whole_server: Any,
    empty_postgres_url: str,
    run_worker: RunWorker,
    folder: Path,
    begin_on: BeginOn,
) -> None:
    api = whole_server.api
    errors = [_away()]

    def answers(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) > 1 and errors:
            raise errors.pop()
        return _reads_and_answers(messages, info)

    async def agent() -> dict[str, Any]:
        (one,) = (await api.get(f"/api/runs/{run_id}/agents")).json()
        return dict(one)

    run_id = await begin_on(folder, "Read notes.txt.")
    async with run_worker(answers, folder):
        await _wait_for(api, run_id, "agent_paused", 1)
        before = await agent()
        await whole_server.stop()
        if not by_person:
            # Its time comes while no server is there.
            with psycopg.connect(empty_postgres_url) as connection:
                connection.execute("UPDATE agents SET goes_on_at = now()")
        await whole_server.start()
        if by_person:
            assert await agent() == before
            answer = await api.post(f"/api/agents/{before['id']}/go-on")
            assert answer.status_code == 204
        await _wait_for(api, run_id, "agent_finished", 1)
    assert before["state"] == "paused"
    events = await _events(api, run_id)
    (went_on,) = [one for one in events if one["kind"] == "agent_went_on"]
    assert (went_on["turn"], went_on["data"]["reason"]) == (2, "pause_over")
    # What the agent did before the pause is not done again.
    assert [one["kind"] for one in events].count("tool_called") == 1


async def test_a_task_of_an_agent_at_its_end_is_dropped(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    folder: Path,
    begin_on: BeginOn,
    tasks_left: TasksLeft,
) -> None:
    run_id = await begin_on(folder, "Read notes.txt.")
    async with run_worker(_reads_and_answers, folder):
        await _wait_for(api, run_id, "agent_finished", 1)
    # Its worker confirmed the task, so it does not come again. The one that removes the
    # copy in which the agent read can come after the end of that worker.
    left = await tasks_left()
    assert [one for one in left if not isinstance(one, RemoveReadingCopy)] == []

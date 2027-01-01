"""An agent takes what a person writes to it before its next request."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.console import (
    AskConsole,
    ConsoleBriefing,
    Done,
    Mode,
    SummarizeRun,
)
from benethos_officina_common.messaging.events import AgentFinished, Event, MessageTaken
from benethos_officina_common.messaging.turns import (
    Briefing,
    PersonMessage,
    Step,
    StepStored,
    Workplace,
)
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent, WorkplaceOfAgent
from given_copies import copies_of, reading_of
from given_messages import given

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
RUN = uuid4()
# What a model gets for a call that ended its run.
ENDED = "Final result processed."
CONSOLE = given(
    ConsoleBriefing,
    place=1,
    conversation=None,
    folds=False,
    summary_size=1_000,
    notices=None,
    overview="No thread is open.",
    papers=("a.txt",),
    results=Mode.AUTO,
    questions=Mode.AUTO,
)
READER = given(
    AgentType,
    name="reader",
    description="Reads files.",
    model="small",
    tools=("read_file",),
    spawns=(),
    instructions="Read what the task needs.",
)
NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)


def _written(text: str, after: int = 0) -> PersonMessage:
    return PersonMessage(id=uuid4(), text=text, time=NOW + timedelta(seconds=after))


def _texts(messages: list[ModelMessage]) -> list[str]:
    """Return what the model gets, without its own answers.

    A line of a file comes with its number and a tab before it.
    """
    return [
        str(part.content).rpartition("\t")[2]
        for one in messages
        if isinstance(one, ModelRequest)
        for part in one.parts
        if isinstance(part, UserPromptPart | ToolReturnPart)
    ]


class Server:
    """Keeps the steps of one agent and hands it messages, as the server does."""

    def __init__(self, *arrive: tuple[int, PersonMessage]) -> None:
        # Each message with the number of the step whose answer brings it.
        self.arrive = list(arrive)
        self.waiting: Messages = tuple(one for step, one in arrive if step == 0)
        self.steps: list[Step] = []
        self.events: list[Event] = []
        self.asked_with: list[list[str]] = []
        self.instructions: list[str | None] = []
        # The worker is lost once this step is stored.
        self.lost_after: int | None = None
        # The briefing of a coordinator, which ends its run with a call.
        self.console: ConsoleBriefing | None = None
        self.summaries: list[str] = []
        # The copies and the workplace of the agent. Without them it only reads.
        self.place: tuple[Copies, WorkplaceOfAgent] | None = None
        # The worker is lost before an event of this kind is reported.
        self.lost_before: str | None = None

    async def ask_console(self, request: AskConsole) -> Done:
        assert isinstance(request.request, SummarizeRun)
        self.summaries.append(request.request.text)
        return Done(text="Done.")

    async def _store(
        self, step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        assert step.number == len(self.steps) + 1
        assert set(takes) <= set(self.waiting)
        self.steps.append(step)
        new = tuple(one for number, one in self.arrive if number == step.number)
        self.waiting = tuple(one for one in self.waiting if one not in takes) + new
        if step.number == self.lost_after:
            raise ServerConnectionError("gone")
        return given(StepStored, messages=self.waiting)

    async def _report(self, event: Event) -> None:
        if event.kind == self.lost_before:
            raise ServerConnectionError("gone")
        self.events.append(event)

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.asked_with.append(_texts(messages))
        self.instructions.append(info.instructions)
        if not any(isinstance(one, ModelResponse) for one in messages):
            return ModelResponse([ToolCallPart("read_file", {"path": "a.txt"})])
        text = f"I got {self.asked_with[-1][-1]}"
        if self.console is None:
            return ModelResponse([TextPart(text)])
        return ModelResponse(
            [ToolCallPart("end_run", {"answer": text, "summary": text})]
        )

    async def turn(self, folder: Path, number: int = 1) -> list[Event]:
        """Work through a turn and return its events."""
        briefing = given(
            Briefing,
            turn=number,
            went_on="worker_lost" if number > 1 else None,
            type=READER,
            task="Read a.txt.",
            project_id=None,
            instructions=None,
            record=None,
            thread_branch=None,
            lacks_repository=False,
            last_step=len(self.steps),
            last_seq=len(self.events),
            confirm_within=30,
            max_requests=50,
            spawns=(),
            workflows=(),
            workflow=None,
            check=None,
            results=None,
            console=self.console,
            messages=self.waiting,
        )
        before = len(self.events)
        # It answers what a coordinator asks, and nothing else.
        server: Any = self
        copies, workplace = self.place or (reading_of(folder), None)
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(list(self.steps), self._store, briefing.messages),
            PlaceOfAgent(
                copies,
                RUN,
                Tree(server, uuid4(), number),
                workplace=workplace,
            ),
            Reporter(uuid4(), uuid4(), number, before, self._report),
        )
        return self.events[before:]

    @property
    def result(self) -> str:
        last = self.events[-1]
        assert isinstance(last, AgentFinished)
        return last.data.result.text

    @property
    def taken(self) -> list[UUID]:
        return [one.data.id for one in self.events if isinstance(one, MessageTaken)]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "a.txt").write_text("words")
    return tmp_path


# The steps are the task, the call, its result and the last answer.
@pytest.mark.parametrize(
    ("arrives", "asked_with"),
    [
        # With the briefing.
        (0, [["Read a.txt.", "first", "second"], ["words"]]),
        # With the answer to the first request, so before the model is asked.
        (1, [["Read a.txt.", "first", "second"], ["words"]]),
        # While the model answers. The call that it made runs first.
        (2, [["Read a.txt."], ["words", "first", "second"]]),
        # Together with the result of the call.
        (3, [["Read a.txt."], ["words", "first", "second"]]),
        # The agent has answered already. It goes on in the same turn.
        (4, [["Read a.txt."], ["words"], ["first", "second"]]),
    ],
)
async def test_the_next_request_holds_the_messages_that_wait_in_their_order(
    arrives: int, asked_with: list[list[str]], folder: Path
) -> None:
    messages = [_written("first"), _written("second")]
    server = Server(*[(arrives, one) for one in messages])
    await server.turn(folder)
    # What a request adds to the one before it.
    seen: list[str] = []
    for got, wanted in zip(server.asked_with, asked_with, strict=True):
        assert got[: len(seen)] == seen
        assert got[len(seen) :] == wanted
        seen = got
    assert server.waiting == ()
    assert server.taken == [one.id for one in messages]
    assert server.result == f"I got {seen[-1]}"
    kinds = [one.kind for one in server.events]
    assert kinds[kinds.index("message_taken") + 2] == "model_requested"
    assert server.instructions == [READER.instructions] * len(asked_with)


async def test_messages_that_arrive_one_after_another_all_go_in(folder: Path) -> None:
    # The same text twice is two messages.
    messages = [_written("more", after) for after in range(3)]
    server = Server(*enumerate(messages, 1))
    await server.turn(folder)
    assert server.asked_with[0] == ["Read a.txt.", "more", "more", "more"]
    assert server.taken == [one.id for one in messages]


@pytest.mark.parametrize("console", [None, CONSOLE], ids=["agent", "coordinator"])
@pytest.mark.parametrize("lost_after", [1, 2, 3, 4, 5, 6])
@pytest.mark.parametrize("arrives", [1, 2, 3, 4])
async def test_a_lost_worker_loses_no_message_and_gives_none_twice(
    arrives: int, lost_after: int, console: ConsoleBriefing | None, folder: Path
) -> None:
    server = Server((arrives, _written("first")))
    server.console = console
    server.lost_after = lost_after
    turn = 1
    while server.events[-1:] == [] or server.events[-1].kind != "agent_finished":
        try:
            await server.turn(folder, turn)
        except ServerConnectionError:
            turn += 1
    assert server.waiting == ()
    # The last request holds everything, and the message once.
    got = [one for one in server.asked_with[-1] if one != ENDED]
    assert sorted(one.splitlines()[-1] for one in got) == [
        "Read a.txt.",
        "first",
        "words",
    ]
    assert turn == (2 if lost_after <= len(server.steps) else 1)
    assert len(set(server.instructions)) == 1
    if console is not None:
        # The summary of the last answer counts, and it knows the message.
        assert server.summaries[-1] == server.result


def _in_a_copy(repository: Path, folder: Path) -> Server:
    """Return the server of an agent that has a copy of its own with a new file."""
    (folder / "copies").mkdir()
    copies = copies_of(repository, folder / "copies")
    workplace = given(Workplace, owner=uuid4(), origin=None)
    made = copies.open(RUN, workplace, new=True).working_copy
    (made / "a.txt").write_text("words")
    server = Server()
    server.place = copies, WorkplaceOfAgent(workplace, own=True, new=False)
    return server


@pytest.mark.parametrize(
    ("lost_after", "lost_before", "last"),
    # The work is stored when its branch is reported. Before that the agent goes on.
    [(4, None, "I got Go on"), (None, "branch_stored", "I got words")],
)
async def test_a_message_does_not_fail_an_agent_whose_work_is_stored(
    lost_after: int | None,
    lost_before: str | None,
    last: str,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    server = _in_a_copy(trial_repository, tmp_path)
    server.lost_after, server.lost_before = lost_after, lost_before
    with pytest.raises(ServerConnectionError):
        await server.turn(tmp_path)
    server.lost_after = server.lost_before = None
    server.waiting = (_written("Go on"),)
    asked = len(server.asked_with)
    events = await server.turn(tmp_path, 2)
    assert [one.kind for one in events[-2:]] == ["branch_stored", "agent_finished"]
    assert server.result.splitlines()[0] == last
    assert len(server.asked_with) == asked + (lost_before is None)


# Its workplace is closed before the branch is reported, and gone before the last event.
@pytest.mark.parametrize("lost_before", ["branch_stored", "agent_finished"])
@pytest.mark.parametrize("console", [None, CONSOLE], ids=["text", "tool"])
@pytest.mark.parametrize("waiting", [(), ("Go on",)])
async def test_an_agent_that_had_ended_ends_after_its_worker_was_lost(
    waiting: tuple[str, ...],
    console: ConsoleBriefing | None,
    lost_before: str,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    server = _in_a_copy(trial_repository, tmp_path)
    server.console, server.lost_before = console, lost_before
    with pytest.raises(ServerConnectionError):
        await server.turn(tmp_path)
    server.lost_before = None
    server.waiting = tuple(_written(one) for one in waiting)
    asked = len(server.asked_with)
    events = await server.turn(tmp_path, 2)
    assert [one.kind for one in events[-2:]] == ["branch_stored", "agent_finished"]
    assert server.result == "I got words"
    # The model is not asked again. A call that ended the run is made once more.
    assert len(server.asked_with) == asked


async def test_an_agent_that_had_not_ended_fails_without_its_workplace(
    trial_repository: Path, tmp_path: Path
) -> None:
    server = _in_a_copy(trial_repository, tmp_path)
    # Its last answer calls a tool that needs the workplace.
    server.console, server.lost_after = CONSOLE, 2
    with pytest.raises(ServerConnectionError):
        await server.turn(tmp_path)
    server.lost_after = None
    assert server.place is not None
    copies, one = server.place
    copies.remove(one.workplace)
    events = await server.turn(tmp_path, 2)
    assert [one.kind for one in events] == ["agent_went_on", "agent_failed"]


def _calls(kind: str, task: str) -> ModelResponse:
    return ModelResponse([ToolCallPart("spawn_agent", {"type": kind, "task": task})])


async def _wait_for(api: httpx.AsyncClient, run: str, state: str) -> dict[str, Any]:
    """Wait until the first agent of a run has a state, and return the agent."""
    async with asyncio.timeout(20):
        while True:
            root, *_ = (await api.get(f"/api/runs/{run}/agents")).json()
            if root["state"] == state:
                return dict(root)
            await asyncio.sleep(0.02)


async def test_a_message_changes_what_an_agent_does_in_the_same_run(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    (folder / "b.txt").write_text("other words")
    asked, go_on = asyncio.Event(), asyncio.Event()

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        texts = _texts(messages)
        if len(messages) == 1:
            asked.set()
            await go_on.wait()
            return ModelResponse([ToolCallPart("read_file", {"path": "a.txt"})])
        if texts[-1] == "Read b.txt too.":
            return ModelResponse([ToolCallPart("read_file", {"path": "b.txt"})])
        return ModelResponse([TextPart(texts[-1])])

    run = await begin_on(folder, "Read.", "reader")
    async with run_worker(answer, folder):
        await asked.wait()
        (root,) = (await api.get(f"/api/runs/{run}/agents")).json()
        url = f"/api/agents/{root['id']}/messages"
        assert (
            await api.post(url, json={"text": "Read b.txt too."})
        ).status_code == 204
        go_on.set()
        await _wait_for(api, run, "finished")
    events = (await api.get(f"/api/runs/{run}/events")).json()
    kinds = [one["kind"] for one in events]
    assert kinds.index("message_taken") > kinds.index("tool_returned")
    assert events[-1]["data"]["result"]["text"].endswith("other words")
    assert (await api.post(url, json={"text": "Too late."})).status_code == 409


async def test_an_agent_that_waits_gets_a_message_with_the_results(
    api: httpx.AsyncClient, run_worker: RunWorker, folder: Path, begin_on: BeginOn
) -> None:
    go_on = asyncio.Event()
    last: list[list[str]] = []

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        texts = _texts(messages)
        if texts[0].endswith("a part"):
            await go_on.wait()
            return ModelResponse([TextPart("done")])
        if len(messages) == 1:
            return _calls("helper", "a part")
        last.append(texts[1:])
        return ModelResponse([TextPart("all done")])

    run = await begin_on(folder, "Hand it on.")
    async with run_worker(answer, folder):
        root = await _wait_for(api, run, "waiting")
        for text in ("first", "second"):
            await api.post(f"/api/agents/{root['id']}/messages", json={"text": text})
        go_on.set()
        await _wait_for(api, run, "finished")
    ((result, *messages),) = last
    assert "done" in result
    assert messages == ["first", "second"]

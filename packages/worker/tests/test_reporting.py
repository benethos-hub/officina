"""The steps of a run become events, in order and without a gap."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.profiles import ModelProfile
from pydantic_ai.usage import RequestUsage

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    Event,
    ModelResponded,
    ToolCalled,
    ToolReturned,
    event_from_bytes,
    event_to_bytes,
)
from benethos_officina_common.messaging.turns import Briefing, Step, StepStored
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_worker.agent import build_agent
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Report, Reporter, checked
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent

# No agent here has a tool that asks it.
NO_TREE: Any = None
READER = AgentType(
    name="reader",
    description="Reads files.",
    model="small",
    tools=("read_file",),
    spawns=(),
    instructions="Read what the task needs.",
)
RUN = uuid4()
AGENT = uuid4()


def _model(*answers: ModelResponse | Exception) -> FunctionModel:
    """A stand-in that gives one answer after another."""
    remaining = list(answers)

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        following = remaining.pop(0)
        if isinstance(following, Exception):
            raise following
        return following

    return FunctionModel(answer, profile=ModelProfile(context_window=9_000))


def _calls(*calls: ToolCallPart, text: str = "") -> ModelResponse:
    parts = [TextPart(text)] if text else []
    usage = RequestUsage(
        input_tokens=10,
        output_tokens=5,
        cache_read_tokens=6,
        cache_write_tokens=3,
        output_reasoning_tokens=4,
    )
    return ModelResponse([*parts, *calls], usage=usage)


def _says(text: str) -> ModelResponse:
    return ModelResponse(
        [TextPart(text)], usage=RequestUsage(input_tokens=20, output_tokens=7)
    )


def _read(path: str, call_id: str = "call-1") -> ToolCallPart:
    return ToolCallPart("read_file", {"path": path}, tool_call_id=call_id)


async def _work(model: FunctionModel, directory: Path, report: Report) -> None:
    """Work through a first turn whose steps go nowhere."""

    async def store(
        step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        return StepStored(messages=())

    briefing = Briefing(
        turn=1,
        went_on=None,
        type=READER,
        task="a task",
        project_id=None,
        instructions=None,
        record=None,
        from_memory="Pinned: Red.",
        thread_branch=None,
        lacks_repository=False,
        last_step=0,
        last_seq=0,
        confirm_within=30,
        max_requests=50,
        spawns=(),
        workflows=(),
        workflow=None,
        check=None,
        results=None,
        console=None,
        messages=(),
    )
    copies = Copies(Repositories(directory), None)
    await work_turn(
        lambda briefing: build_agent(briefing, model),
        briefing,
        Conversation([], store),
        PlaceOfAgent(copies, uuid4(), Tree(NO_TREE, AGENT, 1)),
        Reporter(RUN, AGENT, 1, 0, report),
    )


async def _run(
    model: FunctionModel, directory: Path, watch: Callable[[Event], None] | None = None
) -> list[Event]:
    """Run the agent and return its events."""
    events: list[Event] = []

    async def report(event: Event) -> None:
        if watch is not None:
            watch(event)
        # An event has to survive the way it takes later.
        events.append(event_from_bytes(event_to_bytes(event)))

    await _work(model, directory, report)
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert {event.run_id for event in events} == {RUN}
    assert {event.agent_id for event in events} == {AGENT}
    assert len({event.id for event in events}) == len(events)
    return events


async def test_a_run_with_one_tool_call_gives_its_events_in_order(
    tmp_path: Path,
) -> None:
    (tmp_path / "notes.txt").write_text("three words here")
    model = _model(_calls(_read("notes.txt"), text="I look."), _says("Done."))
    events = await _run(model, tmp_path)
    assert [event.kind for event in events] == [
        "agent_started",
        "model_requested",
        "model_responded",
        "tool_called",
        "tool_returned",
        "model_requested",
        "model_responded",
        "agent_finished",
    ]
    data = [event.data.model_dump() for event in events]
    assert data == [
        {
            "agent": "reader",
            "model": "small",
            "task": {"text": "a task", "cut": False},
            "record": None,
            "from_memory": {"text": "Pinned: Red.", "cut": False},
            "attachments": None,
        },
        {"request": 1, "purpose": None},
        {
            "text": {"text": "I look.", "cut": False},
            "tools": ("read_file",),
            "tools_cut": False,
            "input_tokens": 10,
            "output_tokens": 5,
            "cache_read_tokens": 6,
            "cache_write_tokens": 3,
            "thinking_tokens": 4,
            "context_window": 9_000,
            "compacts_at": None,
        },
        {
            "call_id": "call-1",
            "tool": "read_file",
            "arguments": {"text": '{"path":"notes.txt"}', "cut": False},
        },
        {
            "call_id": "call-1",
            "tool": "read_file",
            "succeeded": True,
            "result": {"text": "1\tthree words here", "cut": False},
        },
        {"request": 2, "purpose": None},
        {
            "text": {"text": "Done.", "cut": False},
            "tools": (),
            "tools_cut": False,
            "input_tokens": 20,
            "output_tokens": 7,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "thinking_tokens": 0,
            "context_window": 9_000,
            "compacts_at": None,
        },
        {
            "result": {"text": "Done.", "cut": False},
            "requests": 2,
            "input_tokens": 30,
            "output_tokens": 12,
            "outcome": None,
        },
    ]


async def test_a_call_is_reported_before_the_tool_starts(tmp_path: Path) -> None:
    file = tmp_path / "notes.txt"
    file.write_text("before")

    def watch(event: Event) -> None:
        if isinstance(event, ToolCalled):
            file.write_text("after")

    events = await _run(
        _model(_calls(_read("notes.txt")), _says("Done.")), tmp_path, watch
    )
    (returned,) = [event for event in events if isinstance(event, ToolReturned)]
    assert returned.data.result.text == "1\tafter"


async def test_two_calls_in_one_answer_are_paired_by_their_ids(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "b.txt").write_text("b")
    calls = _calls(_read("a.txt", "one"), _read("b.txt", "two"))
    events = await _run(_model(calls, _says("Done.")), tmp_path)
    called = [event.data for event in events if isinstance(event, ToolCalled)]
    returned = [event.data for event in events if isinstance(event, ToolReturned)]
    assert [call.call_id for call in called] == ["one", "two"]
    results = {answer.call_id: answer.result.text for answer in returned}
    assert results == {"one": "1\ta", "two": "1\tb"}


@pytest.mark.parametrize(
    "call",
    [_read("../x"), ToolCallPart("no_such_tool", {}), ToolCallPart("read_file", {})],
    ids=["refused", "unknown tool", "wrong arguments"],
)
async def test_a_call_that_fails_is_marked(call: ToolCallPart, tmp_path: Path) -> None:
    events = await _run(_model(_calls(call), _says("Done.")), tmp_path)
    (returned,) = [event for event in events if isinstance(event, ToolReturned)]
    assert not returned.data.succeeded
    assert returned.data.result.text
    assert events[-1].kind == "agent_finished"


async def test_what_a_model_writes_always_fits_into_an_event(tmp_path: Path) -> None:
    long = "\x00" + "a" * MAX_TEXT
    calls = [
        ToolCallPart("x" * 300, {}, tool_call_id=" " + "i" * 300),
        ToolCallPart("read_file", long, tool_call_id=" "),
    ]
    events = await _run(_model(_calls(*calls, text=long), _says(long)), tmp_path)
    responded = next(event for event in events if isinstance(event, ModelResponded))
    assert responded.data.text.cut
    last = events[-1]
    assert isinstance(last, AgentFinished)
    assert last.data.result.cut


async def test_a_model_that_raises_ends_the_run_as_failed(tmp_path: Path) -> None:
    events = await _run(_model(RuntimeError("no answer")), tmp_path)
    assert [event.kind for event in events] == [
        "agent_started",
        "model_requested",
        "agent_failed",
    ]
    last = events[-1]
    assert isinstance(last, AgentFailed)
    assert (last.data.error, last.data.message.text) == ("RuntimeError", "no answer")


@pytest.mark.parametrize("failing", range(1, 9))
async def test_an_event_that_cannot_be_reported_stops_the_run(
    failing: int, tmp_path: Path
) -> None:
    (tmp_path / "notes.txt").write_text("text")
    seqs: list[int] = []

    async def report(event: Event) -> None:
        seqs.append(event.seq)
        if event.seq == failing:
            raise ServerConnectionError("the server is gone")

    model = _model(_calls(_read("notes.txt")), _says("Done."))
    async with asyncio.timeout(5):
        with pytest.raises(ServerConnectionError, match="the server is gone"):
            await _work(model, tmp_path, report)
    assert seqs == list(range(1, failing + 1))


def test_a_verdict_on_a_command_fits_into_an_event() -> None:
    verdict = Verdict("judge", "refuse", "a" * (MAX_TEXT + 1), 9, 4)
    data = checked(" " + "i" * 300, verdict)
    assert (data.stage, data.verdict, data.reason.cut) == ("judge", "refuse", True)
    assert (data.input_tokens, data.output_tokens) == (9, 4)

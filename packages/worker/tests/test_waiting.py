"""A turn that ends with calls that wait, and the turn after it."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.console import Done
from benethos_officina_common.messaging.events import (
    AgentFinished,
    AgentReminded,
    AgentWaits,
    Event,
    ToolReturned,
)
from benethos_officina_common.messaging.memory import AskMemory, ListUndecided
from benethos_officina_common.messaging.tree import (
    Accepted,
    AskVerdict,
    CallResult,
    CallResults,
    SendMessage,
    SpawnAgent,
)
from benethos_officina_common.messaging.turns import (
    Briefing,
    Step,
    StepStored,
    TypeChoice,
)
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given

LEAD = given(
    AgentType,
    name="lead",
    description="Leads.",
    model="small",
    tools=("read_file",),
    spawns=("helper",),
    instructions="Lead.",
)
HELPER = (given(TypeChoice, name="helper", description="Helps."),)
CHILD = uuid4()
FAILED = CallResults(
    step=2,
    results=(
        CallResult(call_id="spawn", outcome="failed", agent_id=CHILD, text="broken"),
    ),
)


class Server:
    """Keeps the steps, the events and the children of one agent."""

    def __init__(self) -> None:
        self.steps: list[Step] = []
        self.events: list[Event] = []
        self.spawned: set[tuple[int, str]] = set()
        self.returned: list[ToolReturnPart] = []
        self.asked: list[AskVerdict] = []
        self.agent_id: UUID = uuid4()
        # The points that the agent did not decide on, and each question for them.
        self.undecided = ""
        self.asked_for_points: list[str] = []

    async def spawn_agent(self, request: SpawnAgent) -> Accepted:
        self.spawned.add((request.step, request.call_id))
        return Accepted()

    async def send_message(self, request: SendMessage) -> Accepted:
        raise NotImplementedError

    async def ask_memory(self, request: AskMemory) -> Done:
        assert request.request == ListUndecided()
        self.asked_for_points.append(request.call_id)
        return Done(text=self.undecided)

    async def ask_verdict(self, request: AskVerdict) -> Accepted:
        self.asked.append(request)
        return Accepted()

    def _answer(self, messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            read = ToolCallPart("read_file", {"path": "a.txt"}, tool_call_id="read")
            task = {"type": "helper", "task": "Help."}
            return ModelResponse(
                [read, ToolCallPart("spawn_agent", task, tool_call_id="spawn")]
            )
        self.returned = [
            part
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        return ModelResponse([TextPart("done")])

    async def _store(
        self, step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        assert step.number == len(self.steps) + 1
        self.steps.append(step)
        return given(StepStored, messages=())

    async def _report(self, event: Event) -> None:
        self.events.append(event)

    async def turn(
        self,
        folder: Path,
        number: int = 1,
        results: CallResults | None = None,
        kind: AgentType = LEAD,
    ) -> list[Event]:
        """Work through a turn and return its events."""
        briefing = given(
            Briefing,
            turn=number,
            went_on="results" if number > 1 else None,
            type=kind,
            task="Lead.",
            project_id=None,
            instructions=None,
            record=None,
            thread_branch=None,
            lacks_repository=False,
            last_step=len(self.steps),
            last_seq=len(self.events),
            confirm_within=30,
            max_requests=50,
            spawns=HELPER,
            workflows=(),
            workflow=None,
            check=None,
            results=results,
            console=None,
            messages=(),
        )
        before = len(self.events)
        copies = reading_of(folder)
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(list(self.steps), self._store),
            PlaceOfAgent(
                copies,
                uuid4(),
                Tree(self, self.agent_id, number),
            ),
            Reporter(uuid4(), self.agent_id, number, before, self._report),
        )
        return self.events[before:]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "a.txt").write_text("words")
    return tmp_path


async def test_the_other_results_are_stored_before_the_agent_waits(
    folder: Path,
) -> None:
    server = Server()
    *_, last = await server.turn(folder)
    assert isinstance(last, AgentWaits)
    assert [call.call_id for call in last.data.calls] == ["spawn"]
    assert len(server.steps) == 3
    assert server.spawned == {(2, "spawn")}


@pytest.mark.parametrize("stored", [1, 2, 3])
async def test_a_worker_that_is_lost_before_the_agent_waits_changes_nothing(
    stored: int, folder: Path
) -> None:
    server = Server()
    await server.turn(folder)
    server.steps = server.steps[:stored]
    *_, last = await server.turn(folder, number=2)
    assert isinstance(last, AgentWaits)
    assert [call.call_id for call in last.data.calls] == ["spawn"]
    assert len(server.steps) == 3
    # The same call again is the same child.
    assert server.spawned == {(2, "spawn")}


@pytest.mark.parametrize("stored", [3, 4, 5])
async def test_the_model_sees_every_result_once(stored: int, folder: Path) -> None:
    server = Server()
    await server.turn(folder)
    await server.turn(folder, number=2, results=FAILED)
    assert len(server.steps) == 5
    # Another worker goes on, and the results come with the briefing again.
    server.steps = server.steps[:stored]
    events = await server.turn(folder, number=3, results=FAILED)
    assert events[-1].kind == "agent_finished"
    assert len(server.steps) == 5
    assert [(part.tool_call_id, part.content) for part in server.returned] == [
        ("read", "1\twords"),
        ("spawn", f"The agent {CHILD} has failed.\nbroken"),
    ]


async def test_a_result_from_outside_is_reported_once(folder: Path) -> None:
    server = Server()
    await server.turn(folder)
    events = await server.turn(folder, number=2, results=FAILED)
    assert [event.kind for event in events] == [
        "agent_went_on",
        "tool_returned",
        "model_requested",
        "model_responded",
        "agent_finished",
    ]
    returned = events[1]
    assert isinstance(returned, ToolReturned)
    assert returned.data.call_id == "spawn"
    assert not returned.data.succeeded
    assert returned.data.result.text == "broken"


@pytest.mark.parametrize("undecided", ["", "- 41, fact: The fee is rounded up."])
async def test_an_agent_hears_once_of_the_points_that_it_did_not_decide_on(
    undecided: str, folder: Path
) -> None:
    server = Server()
    server.undecided = undecided
    await server.turn(folder)
    kind = LEAD.model_copy(update={"tools": ("read_file", "take_in_point")})
    points = "It hands you these points:\n- 41, fact: The fee is rounded up."
    call = CallResult(
        call_id="spawn", outcome="finished", agent_id=CHILD, text="So.", points=points
    )
    results = CallResults(step=2, results=(call,))
    events = await server.turn(folder, 2, results, kind)
    # The points stand behind the answer that the model gets.
    assert str(server.returned[-1].content) == (
        f"The agent {CHILD} has finished:\nSo.\n\n{points}"
    )
    reminded = [one for one in events if isinstance(one, AgentReminded)]
    assert len(reminded) == bool(undecided)
    assert all(undecided in one.data.text.text for one in reminded)
    assert isinstance(events[-1], AgentFinished)
    assert events[-1].data.requests == 3 if undecided else 2
    assert server.asked_for_points == ["undecided"]


class _LongServer(Server):
    """An agent that reads many times before it does what comes next."""

    def __init__(self, reads: int) -> None:
        super().__init__()
        self.reads = reads
        self.undecided = "- 41, fact: The fee is rounded up."

    def _answer(self, messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        answers = sum(isinstance(one, ModelResponse) for one in messages)
        if answers < self.reads:
            call_id = f"read-{answers}"
            read = ToolCallPart("read_file", {"path": "a.txt"}, tool_call_id=call_id)
            return ModelResponse([read])
        if answers == self.reads and len(self.steps) < 2 * self.reads + 2:
            task = {"type": "helper", "task": "Help."}
            spawn = ToolCallPart("spawn_agent", task, tool_call_id="spawn")
            return ModelResponse([spawn])
        return ModelResponse([TextPart("done")])


async def test_an_agent_with_many_turns_behind_it_is_still_reminded(
    folder: Path,
) -> None:
    server = _LongServer(reads=46)
    kind = LEAD.model_copy(update={"tools": ("read_file", "take_in_point")})
    *_, waits = await server.turn(folder, kind=kind)
    assert isinstance(waits, AgentWaits)
    results = CallResults(step=len(server.steps), results=FAILED.results)
    events = await server.turn(folder, 2, results, kind)
    assert len([one for one in events if isinstance(one, AgentReminded)]) == 1
    assert isinstance(events[-1], AgentFinished)


async def test_an_agent_near_the_limit_of_its_turn_is_not_reminded(
    folder: Path,
) -> None:
    class Ends(_LongServer):
        def _answer(
            self, messages: list[ModelMessage], info: AgentInfo
        ) -> ModelResponse:
            answers = sum(isinstance(one, ModelResponse) for one in messages)
            if answers < self.reads:
                return super()._answer(messages, info)
            return ModelResponse([TextPart("done")])

    server = Ends(reads=45)
    kind = LEAD.model_copy(update={"tools": ("read_file", "take_in_point")})
    events = await server.turn(folder, kind=kind)
    assert not [one for one in events if isinstance(one, AgentReminded)]
    assert isinstance(events[-1], AgentFinished)
    assert events[-1].data.requests == 46
    assert server.asked_for_points == []


async def test_an_agent_that_takes_no_points_in_is_not_reminded(folder: Path) -> None:
    server = Server()
    server.undecided = "- 41, fact: The fee is rounded up."
    await server.turn(folder)
    *_, last = await server.turn(folder, 2, FAILED)
    assert isinstance(last, AgentFinished)
    assert server.asked_for_points == []

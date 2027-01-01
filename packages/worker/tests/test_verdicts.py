"""An agent waits for a person when the judge is unsure of a command."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.events import (
    AgentWaits,
    CommandChecked,
    Event,
    ToolReturned,
)
from benethos_officina_common.messaging.tree import (
    Accepted,
    AskVerdict,
    CallResult,
    CallResults,
    NotAllowed,
    SendMessage,
    SpawnAgent,
)
from benethos_officina_common.messaging.turns import Briefing, Step, StepStored
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.shared.containers import Ended
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given, usual

ENGINEER = given(
    AgentType,
    name="engineer",
    description="Changes files.",
    model="default",
    tools=("run_command",),
    spawns=(),
    workplace="own",
    checks="careful",
    instructions="Work.",
)


class Place(PlaceOfAgent):
    """Stands in for the copy, the check and the container of an agent."""

    within = 300.0

    def __init__(self, folder: Path, *, asks_person: bool = True) -> None:
        copies = reading_of(folder)
        super().__init__(copies, uuid4(), Tree(self, uuid4(), 1))
        self._folder = folder
        self.asks_person = asks_person
        self.checked: list[str] = []
        self.ran: list[str] = []
        self.asked: list[AskVerdict] = []
        self.answer: Accepted | NotAllowed = Accepted()

    async def open(self, *, closed: bool = False) -> Surroundings:
        return Surroundings(Parts(self._folder), self._tree, self)

    async def check(
        self, call_id: str, command: str, skills: tuple[str, ...] = ()
    ) -> Verdict:
        self.checked.append(command)
        return Verdict("judge", "allow" if command == "ls" else "unsure", "Who knows?")

    async def run(self, call_id: str, command: str) -> Ended:
        self.ran.append(command)
        return Ended(0, "words")

    async def ask_verdict(self, request: AskVerdict) -> Accepted | NotAllowed:
        self.asked.append(request)
        return self.answer

    async def spawn_agent(self, request: SpawnAgent) -> Accepted:
        raise NotImplementedError

    async def send_message(self, request: SendMessage) -> Accepted:
        raise NotImplementedError


class Turns:
    """The turns of one agent that runs some commands in its first answer."""

    def __init__(self, place: Place, *commands: str) -> None:
        self._place = place
        self._commands = commands
        self.steps: list[Step] = []
        self.said: dict[str, Any] = {}
        self._last_seq = 0

    def _answer(self, messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            return ModelResponse(
                [
                    ToolCallPart("run_command", {"command": one}, tool_call_id=one)
                    for one in self._commands
                ]
            )
        for message in messages:
            for part in message.parts:
                if isinstance(part, ToolReturnPart):
                    self.said[part.tool_call_id] = part.content
        return ModelResponse([TextPart("done")])

    async def turn(self, number: int = 1, **outcomes: Any) -> list[Event]:
        """Work through a turn that begins with verdicts and return its events."""
        events: list[Event] = []

        async def store(
            step: Step, takes: Messages, meets: UUID | None = None
        ) -> StepStored:
            self.steps.append(step)
            return given(StepStored, messages=())

        async def report(event: Event) -> None:
            events.append(event)

        results = [
            CallResult(call_id=one, outcome=outcome, agent_id=None, text="")
            for one, outcome in outcomes.items()
        ]
        briefing = Briefing.model_construct(
            **usual(
                Briefing,
                turn=number,
                went_on="results" if results else None,
                type=ENGINEER,
                task="Work.",
                project_id=None,
                instructions=None,
                record=None,
                thread_branch=None,
                lacks_repository=False,
                messages=(),
                max_requests=50,
                spawns=(),
                workflows=(),
                workflow=None,
                results=CallResults(step=2, results=tuple(results))
                if results
                else None,
                console=None,
            )
        )
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(list(self.steps), store),
            self._place,
            Reporter(uuid4(), uuid4(), number, self._last_seq, report),
        )
        self._last_seq += len(events)
        return events


async def test_an_agent_waits_when_the_judge_is_unsure(tmp_path: Path) -> None:
    place = Place(tmp_path)
    turns = Turns(place, "make", "ls")
    *_, last = await turns.turn()
    assert isinstance(last, AgentWaits)
    assert [(one.call_id, one.waits_for) for one in last.data.calls] == [
        ("make", "verdict")
    ]
    assert [(one.step, one.command, one.reason) for one in place.asked] == [
        (2, "make", "Who knows?")
    ]
    assert place.ran == ["ls"]


async def test_a_command_that_a_person_allows_runs_without_another_check(
    tmp_path: Path,
) -> None:
    place = Place(tmp_path)
    turns = Turns(place, "make", "ls")
    await turns.turn()
    events = await turns.turn(2, make="allowed")
    assert [event.kind for event in events] == [
        "agent_went_on",
        "command_checked",
        "tool_returned",
        "model_requested",
        "model_responded",
        "agent_finished",
    ]
    checked, returned = events[1], events[2]
    assert isinstance(checked, CommandChecked)
    assert (checked.data.stage, checked.data.verdict) == ("person", "allow")
    assert isinstance(returned, ToolReturned)
    assert returned.data.succeeded
    assert place.checked == ["make", "ls"]
    assert place.ran == ["ls", "make"]
    assert turns.said["make"] == "The command ended with exit code 0.\nwords"


async def test_a_command_that_a_person_refuses_does_not_run(tmp_path: Path) -> None:
    place = Place(tmp_path)
    turns = Turns(place, "make", "ls")
    await turns.turn()
    events = await turns.turn(2, make="refused")
    checked, returned = events[1], events[2]
    assert isinstance(checked, CommandChecked)
    assert (checked.data.stage, checked.data.verdict) == ("person", "refuse")
    assert isinstance(returned, ToolReturned)
    assert not returned.data.succeeded
    assert place.ran == ["ls"]
    assert "A person refused the command." in turns.said["make"]


async def test_a_person_decides_on_each_command_by_itself(tmp_path: Path) -> None:
    place = Place(tmp_path)
    turns = Turns(place, "one", "two")
    await turns.turn()
    assert [one.command for one in place.asked] == ["one", "two"]
    await turns.turn(2, one="refused", two="allowed")
    assert place.ran == ["two"]


async def test_a_command_waits_again_when_its_verdict_was_lost(tmp_path: Path) -> None:
    place = Place(tmp_path)
    turns = Turns(place, "make")
    await turns.turn()
    *_, last = await turns.turn(2)
    assert isinstance(last, AgentWaits)
    assert place.ran == []


@pytest.mark.parametrize("asks_person", [True, False])
async def test_a_command_is_refused_when_nobody_can_be_asked(
    asks_person: bool, tmp_path: Path
) -> None:
    place = Place(tmp_path, asks_person=asks_person)
    place.answer = NotAllowed(reason="Not here.")
    turns = Turns(place, "make")
    events = await turns.turn()
    assert events[-1].kind == "agent_finished"
    assert len(place.asked) == asks_person
    assert place.ran == []
    assert ("Not here." if asks_person else "did not run") in turns.said["make"]

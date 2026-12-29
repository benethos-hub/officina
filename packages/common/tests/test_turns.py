"""The task, the requests of a turn and their answers survive the way to bytes."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.descriptions.checks import Check
from agent_xt_common.descriptions.workflows import Workflow
from agent_xt_common.messages import (
    ContractError,
    Message,
    Refused,
    TurnOver,
    answer_from_bytes,
    from_bytes,
    to_bytes,
)
from agent_xt_common.messaging.events import BranchStoredData, CopyKeptData
from agent_xt_common.messaging.tree import (
    TREE_ANSWER,
    Accepted,
    Answer,
    AskVerdict,
    CallResult,
    CallResults,
    NotAllowed,
    Question,
    SendMessage,
    SpawnAgent,
)
from agent_xt_common.messaging.turns import (
    ADD_STEP_ANSWER,
    ANY_TASK,
    BEGIN_TURN_ANSWER,
    COPY_CLOSED_ANSWER,
    MAX_STEP,
    READ_STEPS_ANSWER,
    AddStep,
    BeginTurn,
    Briefing,
    CloseCopy,
    CopyClosed,
    GiveTurnBack,
    Noted,
    NothingToDo,
    ReadSteps,
    Step,
    StepsPage,
    StepStored,
    Task,
    TypeChoice,
    WorkflowChoice,
    WorkingCopy,
)
from agent_xt_common.texts import cut_text

COPY = WorkingCopy(owner=uuid4(), origin=uuid4())
TASK = Task(id=uuid4(), run_id=uuid4(), agent_id=uuid4(), working_copy=COPY)
# Every byte once, since a step is not looked into.
STEP = Step(number=1, message=bytes(range(256)))
READER = AgentType(
    name="reader",
    description="Reads files.",
    model="small",
    tools=("read_file", "run_command"),
    spawns=(),
    working_copy="own",
    network=True,
    checks="careful",
    instructions="Read what the task needs.",
)
BRIEFING = Briefing(
    turn=2,
    went_on="worker_lost",
    type=READER,
    task="Read a file.",
    last_step=3,
    last_seq=9,
    confirm_within=30,
    max_requests=50,
    spawns=(TypeChoice(name="helper", description="Helps."),),
    workflows=(WorkflowChoice(name="help", description="Helps.", lead="helper"),),
    workflow=Workflow(
        name="read", description="Reads.", lead="reader", instructions="Read."
    ),
    check=Check(
        name="careful",
        description="Asks when it is unsure.",
        allow=(r"git status( .*)?",),
        refuse=(r"sudo .*",),
        judge="small",
        person=True,
        instructions="Judge the command.",
    ),
    results=CallResults(
        step=2,
        results=(
            CallResult(call_id="a", outcome="finished", agent_id=uuid4(), text="done"),
        ),
    ),
)
SPAWN = SpawnAgent(
    agent_id=uuid4(),
    turn=1,
    step=2,
    call_id="a",
    type="helper",
    task="Help.",
    workflow=None,
)
CALL: dict[str, Any] = {"agent_id": uuid4(), "turn": 1, "step": 2, "call_id": "a"}
REFUSED = Refused(reason="Not at the moment.")


@pytest.mark.parametrize(
    "message",
    [
        TASK,
        Task(id=uuid4(), run_id=uuid4(), agent_id=uuid4(), working_copy=None),
        BeginTurn(id=uuid4(), task=TASK),
        GiveTurnBack(agent_id=uuid4(), begun_by=uuid4()),
        CopyClosed(
            task=uuid4(),
            owner=uuid4(),
            branch=None,
            kept=CopyKeptData(folder=cut_text("a/folder")),
        ),
        CopyClosed(
            task=uuid4(),
            owner=uuid4(),
            branch=BranchStoredData(branch="work", commit="0a" * 20, origin=None),
            kept=None,
        ),
        AddStep(agent_id=uuid4(), turn=1, step=STEP),
        ReadSteps(agent_id=uuid4(), after=0),
        SPAWN,
        SendMessage(**CALL, message=Question(text="Why?", tried="All.")),
        SendMessage(**CALL, message=Answer(to=uuid4(), text="So.")),
        AskVerdict(**CALL, command="make", reason="Who knows?"),
    ],
    ids=lambda message: type(message).__name__,
)
def test_a_task_and_a_request_survive_the_way_to_bytes_and_back(
    message: Message,
) -> None:
    assert from_bytes(type(message), to_bytes(message)) == message


@pytest.mark.parametrize(
    ("form", "answer"),
    [
        (BEGIN_TURN_ANSWER, BRIEFING),
        (BEGIN_TURN_ANSWER, NothingToDo()),
        (BEGIN_TURN_ANSWER, REFUSED),
        (ADD_STEP_ANSWER, StepStored()),
        (ADD_STEP_ANSWER, TurnOver()),
        (ADD_STEP_ANSWER, REFUSED),
        (READ_STEPS_ANSWER, StepsPage(steps=(STEP,))),
        (READ_STEPS_ANSWER, StepsPage(steps=())),
        (READ_STEPS_ANSWER, REFUSED),
        (COPY_CLOSED_ANSWER, Noted()),
        # A message of the queue is read in the same way.
        (ANY_TASK, TASK),
        (ANY_TASK, CloseCopy(id=uuid4(), run_id=uuid4(), working_copy=COPY)),
        (TREE_ANSWER, Accepted()),
        (TREE_ANSWER, NotAllowed(reason="Too many.")),
        (TREE_ANSWER, TurnOver()),
    ],
)
def test_an_answer_survives_the_way_to_bytes_and_back(
    form: TypeAdapter[Any], answer: Any
) -> None:
    assert answer_from_bytes(form, to_bytes(answer)) == answer


@pytest.mark.parametrize(
    ("form", "message"),
    [
        (ADD_STEP_ANSWER, to_bytes(NothingToDo())),
        (BEGIN_TURN_ANSWER, to_bytes(StepStored())),
        (READ_STEPS_ANSWER, b'{"outcome": "page"}'),
        (READ_STEPS_ANSWER, b""),
    ],
)
def test_an_answer_to_another_request_is_refused(
    form: TypeAdapter[Any], message: bytes
) -> None:
    with pytest.raises(ContractError):
        answer_from_bytes(form, message)


@pytest.mark.parametrize("message", [b"", b"{}", to_bytes(NothingToDo())])
def test_a_broken_request_is_refused(message: bytes) -> None:
    for kind in (Task, BeginTurn, AddStep, ReadSteps):
        with pytest.raises(ContractError):
            from_bytes(kind, message)


@pytest.mark.parametrize("message", [b"", b"a" * (MAX_STEP + 1)])
def test_a_step_is_neither_empty_nor_too_large(message: bytes) -> None:
    with pytest.raises(ValidationError):
        Step(number=1, message=message)


def test_the_largest_step_fits_into_a_message_of_nats() -> None:
    step = Step(number=2**53 - 1, message=b"\xff" * MAX_STEP)
    for message in (
        AddStep(agent_id=uuid4(), turn=2**53 - 1, step=step),
        StepsPage(steps=(step,)),
    ):
        assert len(to_bytes(message)) < 1024 * 1024


def test_a_type_that_says_nothing_about_a_copy_changes_nothing() -> None:
    fields = READER.model_dump(exclude={"working_copy", "network", "checks"})
    kind = AgentType(**fields)
    assert (kind.working_copy, kind.network, kind.checks) == ("none", False, None)

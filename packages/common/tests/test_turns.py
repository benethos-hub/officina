"""The task, the requests of a turn and their answers survive the way to bytes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messages import (
    ContractError,
    Message,
    Refused,
    TurnOver,
    answer_from_bytes,
    from_bytes,
    to_bytes,
)
from benethos_officina_common.messaging import turns
from benethos_officina_common.messaging.beginnings import (
    BEGIN_ANEW_ANSWER,
    AnsweredQuestion,
    BeginAnew,
    NewBeginning,
)
from benethos_officina_common.messaging.console import (
    CONSOLE_ANSWER,
    MAX_NOTICES,
    MAX_OVERVIEW,
    AddLink,
    AddTask,
    AnswerThread,
    AskConsole,
    CloseThread,
    ConsoleBriefing,
    ConsoleRequest,
    Done,
    ListThreads,
    MessageThread,
    Mode,
    OpenThread,
    ReadRun,
    ReadThread,
    ReleaseThread,
    RemoveLink,
    SummarizeConversation,
    SummarizeRun,
)
from benethos_officina_common.messaging.event_data import (
    BranchLeftData,
    BranchStoredData,
    CopyKeptData,
    ThreadBranchData,
)
from benethos_officina_common.messaging.giving_back import GiveTurnBack
from benethos_officina_common.messaging.tree import (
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
from benethos_officina_common.messaging.turns import (
    ADD_STEP_ANSWER,
    ANY_TASK,
    BEGIN_TURN_ANSWER,
    BROUGHT_IN_ANSWER,
    COPY_CLOSED_ANSWER,
    MAX_INSTRUCTIONS,
    MAX_RECORD,
    MAX_STEP,
    READ_STEPS_ANSWER,
    START_FOUND_ANSWER,
    AddStep,
    BeginTurn,
    Briefing,
    BringIn,
    BroughtIn,
    CloseCopy,
    CompactionWish,
    CopyClosed,
    FindPage,
    Noted,
    NothingToDo,
    PersonMessage,
    ReadSteps,
    Remote,
    RemoteState,
    RemoveReadingCopy,
    Source,
    StartFound,
    StartKept,
    Step,
    StepsPage,
    StepStored,
    Task,
    TypeChoice,
    WorkflowChoice,
    Workplace,
)
from benethos_officina_common.texts import (
    MAX_BRANCH,
    MAX_BRANCHES_LEFT,
    MAX_FILES_IN_WORDS,
    MAX_MESSAGE,
    MAX_NAME,
)
from given_messages import given

COMMIT = "0a" * 20
COPY = given(Workplace, owner=uuid4(), origin=uuid4(), start=COMMIT)
SOURCE = given(
    Source,
    repository="parking-fees",
    branch="main",
    commit=COMMIT,
    thread_branch="officina/parking-fees/receipt",
    remote=Remote(address="https://git.example/team/parking.git", branch="main"),
)
MESSAGE = PersonMessage(id=uuid4(), text="Look at b.txt.", time=datetime.now(UTC))
TASK = Task(id=uuid4(), run_id=uuid4(), agent_id=uuid4(), source=SOURCE, workplace=COPY)
BRING_IN = given(
    BringIn,
    id=uuid4(),
    run_id=uuid4(),
    source=SOURCE,
    start_branch=None,
    commit=COMMIT,
    with_files=True,
)
# Every byte once, since a step is not looked into.
STEP = given(Step, number=1, message=bytes(range(256)))
BEGINNING = given(
    NewBeginning,
    today="Monday, 2026-12-28 (UTC)",
    from_memory="A point.",
    console=None,
    messages=(MESSAGE,),
    answers=(AnsweredQuestion(call_id="one", question="Which?", answer="This."),),
    left_out=2,
)
WISH = CompactionWish(id=uuid4(), keep="The prices.", time=datetime.now(UTC))
READER = given(
    AgentType,
    name="reader",
    description="Reads files.",
    model="small",
    effort="low",
    tools=("read_file", "run_command"),
    spawns=(),
    workplace="own",
    network=True,
    remote=True,
    checks="careful",
    instructions="Read what the task needs.",
)
BRIEFING = given(
    Briefing,
    turn=2,
    went_on="worker_lost",
    type=READER,
    task="Read a file.",
    project_id=uuid4(),
    instructions="Write English.",
    record="Run 1 read a.txt.",
    thread_branch="officina/parking/count-cars",
    lacks_repository=False,
    last_step=3,
    last_seq=9,
    confirm_within=30,
    max_requests=50,
    spawns=(given(TypeChoice, name="helper", description="Helps."),),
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
    console=given(
        ConsoleBriefing,
        place=2,
        conversation="Run 1, finished. Its summary:\nCars were counted.",
        folds=False,
        summary_size=1_000,
        notices="The thread cars has finished.",
        overview="No thread is open.",
        papers=("docs/plan", "README.md"),
        results=Mode.AI,
        questions=Mode.MANUAL,
    ),
    messages=(MESSAGE,),
)
SPAWN = SpawnAgent(
    agent_id=uuid4(),
    turn=1,
    step=2,
    call_id="a",
    type="helper",
    task="Help.",
    workflow=None,
    begins_from=uuid4(),
)
CALL: dict[str, Any] = {"agent_id": uuid4(), "turn": 1, "step": 2, "call_id": "a"}
ASKED: tuple[ConsoleRequest, ...] = (
    ListThreads(),
    OpenThread(title="Count cars", task="Count them."),
    AddTask(thread="count-cars", task="Count them again."),
    ReadThread(thread="count-cars"),
    MessageThread(thread="count-cars", text="Bicycles too."),
    AnswerThread(thread="count-cars", answer="All of them."),
    ReleaseThread(thread="count-cars"),
    CloseThread(thread="count-cars", take_result=True),
    ReadRun(run=3),
    AddLink(name="docs", address="https://docs.example/"),
    RemoveLink(name="docs"),
    SummarizeRun(text="Cars were counted."),
    SummarizeConversation(text="Cars and bicycles were counted."),
)
REFUSED = Refused(reason="Not at the moment.")


@pytest.mark.parametrize(
    "message",
    [
        TASK,
        Task(id=uuid4(), run_id=uuid4(), agent_id=uuid4(), source=None, workplace=None),
        BeginTurn(id=uuid4(), task=TASK),
        StartFound(
            agent_id=uuid4(),
            turn=1,
            branch="main",
            commit=COMMIT,
            remote=RemoteState(branch="main", commit=COMMIT),
        ),
        StartFound(agent_id=uuid4(), turn=1, branch=None, commit=COMMIT, remote=None),
        GiveTurnBack(agent_id=uuid4(), begun_by=uuid4()),
        GiveTurnBack(agent_id=uuid4(), begun_by=uuid4(), last_seq=7),
        given(
            CopyClosed,
            task=uuid4(),
            owner=uuid4(),
            branch=None,
            kept=CopyKeptData(folder="a-folder"),
        ),
        CopyClosed(
            task=uuid4(),
            owner=uuid4(),
            branch=BranchStoredData(
                branch="work",
                commit="0a" * 20,
                origin=None,
                thread=ThreadBranchData(branch="lasting", outcome="moved"),
            ),
            kept=None,
            left=(BranchLeftData(branch="left", commit="0b" * 20, origin=None),),
        ),
        given(BroughtIn, task=uuid4(), state="brought_in", branch="main"),
        given(BroughtIn, task=uuid4(), state="failed", branch=None),
        given(AddStep, agent_id=uuid4(), turn=1, step=STEP, takes=()),
        AddStep(
            agent_id=uuid4(),
            turn=1,
            step=Step(number=2, sort="compaction", message=b"1"),
            takes=(),
            meets=WISH.id,
        ),
        ReadSteps(agent_id=uuid4(), after=0),
        BeginAnew(agent_id=uuid4(), turn=1),
        FindPage(agent_id=uuid4(), turn=1, address="https://pages.example/one"),
        SPAWN,
        SendMessage(**CALL, message=Question(text="Why?", tried="All.")),
        SendMessage(**CALL, message=Answer(to=uuid4(), text="So.")),
        AskVerdict(**CALL, command="make", reason="Who knows?"),
        *(AskConsole(**CALL, request=one) for one in ASKED),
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
        (ADD_STEP_ANSWER, given(StepStored, messages=())),
        (ADD_STEP_ANSWER, TurnOver()),
        (ADD_STEP_ANSWER, REFUSED),
        (ADD_STEP_ANSWER, StepStored(messages=(MESSAGE,), wish=WISH)),
        (BEGIN_ANEW_ANSWER, BEGINNING),
        (BEGIN_ANEW_ANSWER, TurnOver()),
        (START_FOUND_ANSWER, StartKept(commit=COMMIT)),
        (START_FOUND_ANSWER, TurnOver()),
        (READ_STEPS_ANSWER, StepsPage(steps=(STEP,))),
        (
            READ_STEPS_ANSWER,
            StepsPage(steps=(Step(number=4, sort="mark", message=b"{}"),)),
        ),
        (READ_STEPS_ANSWER, StepsPage(steps=())),
        (READ_STEPS_ANSWER, REFUSED),
        (COPY_CLOSED_ANSWER, Noted()),
        # A message of the queue is read in the same way.
        (ANY_TASK, TASK),
        (
            ANY_TASK,
            CloseCopy(id=uuid4(), run_id=uuid4(), source=None, workplace=COPY),
        ),
        (ANY_TASK, BRING_IN),
        (BROUGHT_IN_ANSWER, Noted()),
        (ANY_TASK, RemoveReadingCopy(id=uuid4(), run_id=uuid4())),
        (TREE_ANSWER, Accepted()),
        (TREE_ANSWER, NotAllowed(reason="Too many.")),
        (TREE_ANSWER, TurnOver()),
        (CONSOLE_ANSWER, Done(text="The thread cars is open.")),
        (CONSOLE_ANSWER, NotAllowed(reason="There is no such thread.")),
        (CONSOLE_ANSWER, TurnOver()),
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
        (BEGIN_TURN_ANSWER, to_bytes(given(StepStored, messages=()))),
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
        given(Step, number=1, message=message)


def test_the_largest_step_fits_into_a_message_of_nats() -> None:
    step = given(Step, number=2**53 - 1, message=b"\xff" * MAX_STEP)
    for message in (
        given(AddStep, agent_id=uuid4(), turn=2**53 - 1, step=step, takes=()),
        StepsPage(steps=(step,)),
    ):
        assert len(to_bytes(message)) < 1024 * 1024


def test_the_longest_list_of_branches_fits_into_a_message_of_nats() -> None:
    name, commit, owner = "a" * MAX_BRANCH, "a" * 64, uuid4()
    left = BranchLeftData(branch=name, commit=commit, origin=owner)
    thread = ThreadBranchData(branch=name, outcome="beside")
    closed = CopyClosed(
        task=uuid4(),
        owner=owner,
        branch=BranchStoredData(
            branch=name, commit=commit, origin=owner, thread=thread
        ),
        # No sign of a name takes more bytes.
        kept=CopyKeptData(folder="\U0001f600" * MAX_NAME),
        left=(left,) * MAX_BRANCHES_LEFT,
    )
    assert len(to_bytes(closed)) < 1024 * 1024


@pytest.mark.parametrize(
    ("fields", "too_much"),
    [
        ({"instructions": "a" * MAX_INSTRUCTIONS}, {"instructions": "a" * 4_001}),
        ({"record": "a" * MAX_RECORD}, {"record": "a" * 12_001}),
        ({"messages": (MESSAGE,)}, {"messages": (MESSAGE,) * 101}),
    ],
    ids=["instructions", "record", "messages"],
)
def test_what_a_project_and_a_thread_add_has_a_limit(
    fields: dict[str, Any], too_much: dict[str, Any]
) -> None:
    known = dict(BRIEFING)
    assert given(Briefing, **known | fields) == BRIEFING.model_copy(update=fields)
    with pytest.raises(ValidationError):
        given(Briefing, **known | too_much)


@pytest.mark.parametrize(
    "text", ["", "a" * (MAX_MESSAGE + MAX_FILES_IN_WORDS + 1), "a\x00"]
)
def test_a_message_that_cannot_travel_is_refused(text: str) -> None:
    with pytest.raises(ValidationError):
        PersonMessage(id=uuid4(), text=text, time=datetime.now(UTC))


@pytest.mark.parametrize(
    "fields",
    [
        {"repository": "../other"},
        {"repository": "/srv/other"},
        {"repository": ""},
        {"branch": "--upload-pack=x"},
        {"commit": "HEAD"},
        {"commit": "0a" * 19},
        {"thread_branch": "a..b"},
    ],
    ids=str,
)
def test_a_source_leads_nowhere_else(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        given(Source, **dict(SOURCE) | fields)


@pytest.mark.parametrize(
    "address",
    [
        "https://git.example/team/parking.git",
        "http://127.0.0.1:44300/team/parking",
        "https://git.example:8443/a/b/c_d/~e/f%20g",
    ],
)
def test_the_address_of_a_remote_is_taken(address: str) -> None:
    assert Remote(address=address, branch=None).address == address


@pytest.mark.parametrize(
    "address",
    [
        "",
        "https://git.example",
        "https://git.example/",
        # What stands before the host is a credential.
        "https://user@git.example/team/parking",
        "https://user:word@git.example/team/parking",  # pragma: allowlist secret
        "https://git.example/team/parking?key=word",
        "https://git.example/team/parking#part",
        "https://git.example/../parking",
        "https://git.example/team parking",
        "https://git.example/team/parking\n",
        "ssh://git.example/team/parking",
        "file:///srv/parking",
        "ext::sh -c true",
        "--upload-pack=x",
        "https://git.example/" + "a" * 500,
    ],
)
def test_an_address_that_is_no_remote_is_refused(address: str) -> None:
    with pytest.raises(ValidationError):
        Remote(address=address, branch=None)


def test_a_type_that_says_nothing_about_a_copy_changes_nothing() -> None:
    fields = READER.model_dump(
        exclude={"effort", "workplace", "network", "remote", "checks"}
    )
    kind = given(AgentType, **fields)
    assert (kind.workplace, kind.network, kind.checks) == ("none", False, None)
    assert (kind.effort, kind.remote) == (None, False)


@pytest.mark.parametrize(
    ("form", "fields"),
    [
        (OpenThread, {"title": "", "task": "Count."}),
        (OpenThread, {"title": "Cars", "task": ""}),
        (AddTask, {"thread": "Two words", "task": "Count."}),
        (MessageThread, {"thread": "cars", "text": "a" * (MAX_MESSAGE + 1)}),
    ],
)
def test_a_request_of_a_coordinator_has_limits(
    form: type[Message], fields: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        form(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"place": 0},
        {"notices": "a" * (MAX_NOTICES + 1)},
        {"overview": "a" * (MAX_OVERVIEW + 1)},
        {"papers": ("../other",)},
        {"papers": ("docs",) * 21},
        {"results": "never"},
    ],
    ids=str,
)
def test_what_a_console_adds_has_limits(fields: dict[str, Any]) -> None:
    known = dict(BRIEFING.console or ())
    with pytest.raises(ValidationError):
        given(ConsoleBriefing, **known | fields)


def test_a_message_of_a_turn_names_each_of_its_fields() -> None:
    """A default would hide a field that the sender forgot."""
    forms = [
        one
        for one in vars(turns).values()
        if isinstance(one, type)
        and issubclass(one, Message)
        and one.__module__ == turns.__name__
    ]
    assert Briefing in forms
    left_out = {
        name
        for form in forms
        for name, field in form.model_fields.items()
        if not field.is_required()
    }
    assert left_out == {"kind", "outcome"}

"""The steps of a turn are stored one by one, and a later turn goes on."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelHTTPError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentPaused,
    Event,
)
from benethos_officina_common.messaging.turns import (
    MAX_STEP,
    Briefing,
    Step,
    StepStored,
)
from benethos_officina_worker.shared.errors import ServerConnectionError, TurnOverError
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given

# No agent here has a tool that asks it.
NO_TREE: Any = None
READER = given(
    AgentType,
    name="reader",
    description="Reads files.",
    model="small",
    tools=("read_file",),
    spawns=(),
    instructions="Read what the task needs.",
)
USAGE = RequestUsage(input_tokens=10, output_tokens=5)
ANSWERS = [
    ModelResponse(
        [ToolCallPart("read_file", {"path": "a.txt"}, tool_call_id="a")], usage=USAGE
    ),
    ModelResponse([TextPart("It says words.")], usage=USAGE),
]


class Server:
    """Keeps the steps and events of one agent and answers for its model."""

    def __init__(self) -> None:
        self.steps: list[Step] = []
        self.events: list[Event] = []
        self.asked_with: list[int] = []
        self.answers: list[ModelResponse | Exception] = list(ANSWERS)
        # Called before a step is stored.
        self.before_step: Callable[[Step], None] = lambda step: None
        # The same for an event.
        self.before_event: Callable[[Event], None] = lambda event: None

    def _answer(self, messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        # The request is stored before the model is asked.
        assert len(self.steps) == len(messages)
        self.asked_with.append(len(messages))
        answer = self.answers[sum(isinstance(m, ModelResponse) for m in messages)]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def _store(
        self, step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        self.before_step(step)
        assert step.number == len(self.steps) + 1
        self.steps.append(step)
        return given(StepStored, messages=())

    async def _report(self, event: Event) -> None:
        self.before_event(event)
        self.events.append(event)

    async def turn(
        self, directory: Path, number: int = 1, max_requests: int = 50
    ) -> list[str]:
        """Work through a turn and return the kinds of its events."""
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
            max_requests=max_requests,
            spawns=(),
            workflows=(),
            workflow=None,
            check=None,
            results=None,
            console=None,
            messages=(),
        )
        before = len(self.events)
        copies = reading_of(directory)
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(list(self.steps), self._store),
            PlaceOfAgent(
                copies,
                uuid4(),
                Tree(NO_TREE, uuid4(), number),
            ),
            Reporter(uuid4(), uuid4(), number, before, self._report),
        )
        return [event.kind for event in self.events[before:]]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "a.txt").write_text("words")
    return tmp_path


async def test_every_message_is_stored_as_one_step(folder: Path) -> None:
    server = Server()
    await server.turn(folder)
    messages = Conversation(server.steps, server._store).messages
    assert [type(message) for message in messages] == [
        ModelRequest,
        ModelResponse,
        ModelRequest,
        ModelResponse,
    ]
    assert [step.number for step in server.steps] == [1, 2, 3, 4]


@pytest.mark.parametrize(
    ("stored", "asked_with", "kinds"),
    [
        # A stored request is sent once and not stored again.
        (1, [1, 3], ["model_requested", "model_responded", "tool_called"]),
        (2, [3], ["tool_called", "tool_returned", "model_requested"]),
        (3, [3], ["model_requested", "model_responded", "agent_finished"]),
        # The answer was there. Only its report was missing.
        (4, [], ["agent_finished"]),
    ],
)
async def test_a_turn_goes_on_after_the_last_stored_step(
    stored: int, asked_with: list[int], kinds: list[str], folder: Path
) -> None:
    server = Server()
    await server.turn(folder)
    every = list(server.steps)
    server.steps, server.asked_with = every[:stored], []

    went_on = await server.turn(folder, number=2)
    assert went_on[: len(kinds) + 1] == ["agent_went_on", *kinds]
    assert server.asked_with == asked_with
    assert len(server.steps) == len(every)
    last = server.events[-1]
    assert isinstance(last, AgentFinished)
    assert last.data.result.text == "It says words."
    # Also those of the answers that an earlier turn got.
    totals = (last.data.requests, last.data.input_tokens, last.data.output_tokens)
    assert totals == (2, 20, 10)


@pytest.mark.parametrize("error", [TurnOverError(), ServerConnectionError("gone")])
@pytest.mark.parametrize("at", [1, 2, 3, 4])
async def test_a_step_that_is_not_stored_ends_the_work_without_an_event(
    at: int, error: Exception, folder: Path
) -> None:
    server = Server()

    def refuse(step: Step) -> None:
        if step.number == at:
            raise error

    server.before_step = refuse
    with pytest.raises(type(error)):
        await server.turn(folder)
    assert len(server.steps) == at - 1
    assert server.events[-1].kind not in ("agent_finished", "agent_failed")


async def test_a_turn_has_a_largest_number_of_requests(folder: Path) -> None:
    server = Server()
    await server.turn(folder, max_requests=1)
    last = server.events[-1]
    assert isinstance(last, AgentFailed)
    assert last.data.error == "UsageLimitExceeded"
    assert len(server.asked_with) == 1


async def test_a_message_that_is_too_large_fails_the_agent(folder: Path) -> None:
    server = Server()
    server.answers = [ModelResponse([TextPart("a" * MAX_STEP)])]
    await server.turn(folder)
    last = server.events[-1]
    assert isinstance(last, AgentFailed)
    assert last.data.error == "StepTooLargeError"
    assert "700000" in last.data.message.text
    assert len(server.steps) == 1


async def test_a_large_answer_is_stored_without_its_thinking(
    folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    server = Server()
    thinking = ThinkingPart("", signature="a" * MAX_STEP, provider_name="anthropic")
    server.answers = [ModelResponse([thinking, *ANSWERS[0].parts]), ANSWERS[1]]
    await server.turn(folder)
    assert isinstance(server.events[-1], AgentFinished)
    [answer] = ModelMessagesTypeAdapter.validate_json(server.steps[1].message)
    assert [type(one) for one in answer.parts] == [ToolCallPart]
    assert "is stored without thinking" in caplog.text


@pytest.mark.parametrize(
    "wrong",
    [
        ToolCallPart("read_file", {"file": "a.txt"}),
        ToolCallPart("open_file", {"path": "a.txt"}),
        TextPart(""),
    ],
)
@pytest.mark.parametrize(("times", "ends"), [(4, AgentFinished), (5, AgentFailed)])
async def test_an_agent_gets_several_tries_for_a_call(
    wrong: ToolCallPart | TextPart, times: int, ends: type[Event], folder: Path
) -> None:
    server = Server()
    server.answers = [ModelResponse([wrong]) for _ in range(times)] + ANSWERS[1:]
    await server.turn(folder)
    assert isinstance(server.events[-1], ends)
    assert len(server.asked_with) == 5


@pytest.mark.parametrize(
    ("error", "kind", "words"),
    [
        (
            ModelHTTPError.for_category(
                ModelAuthenticationError,
                status_code=401,
                model_name="small",
                body={"error": {"message": "key made-up-value"}},
            ),
            "ModelAuthenticationError",
            "The status was 401 (ModelAuthenticationError).",
        ),
        (
            ModelConnectionError("small", "made-up-value.example:4000 is away"),
            "ModelConnectionError",
            "did not answer (ModelConnectionError).",
        ),
        (
            UnexpectedModelBehavior("It said something else", "made-up-value"),
            "UnexpectedModelBehavior",
            "It said something else",
        ),
    ],
)
async def test_what_a_provider_says_of_an_error_is_told_to_nobody(
    error: Exception,
    kind: str,
    words: str,
    folder: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    server = Server()
    server.answers = [error]
    await server.turn(folder)
    failed = server.events[-1]
    pauses = isinstance(error, ModelAPIError)
    assert isinstance(failed, AgentPaused if pauses else AgentFailed)
    assert failed.data.error == kind
    assert failed.data.message.text.endswith(words)
    assert "made-up-value" not in failed.model_dump_json() + caplog.text


async def test_an_agent_goes_on_after_the_pause_from_its_last_step(
    folder: Path,
) -> None:
    server = Server()
    server.answers = [ANSWERS[0], ModelConnectionError("small", "away")]
    await server.turn(folder)
    assert isinstance(server.events[-1], AgentPaused)
    called = [one.kind for one in server.events].count("tool_called")
    server.answers = list(ANSWERS)
    await server.turn(folder, 2)
    assert isinstance(server.events[-1], AgentFinished)
    # The same request is made again, and no tool runs twice.
    assert len(server.asked_with) == 3
    assert server.asked_with[1] == server.asked_with[2]
    assert [one.kind for one in server.events].count("tool_called") == called


@pytest.mark.parametrize("status", [402, 429])
async def test_an_agent_without_money_pauses_and_says_why(
    status: int, folder: Path
) -> None:
    kind = ModelQuotaExceededError if status == 402 else ModelRateLimitError
    body = {"error": {"type": "budget_exceeded"}}
    server = Server()
    server.answers = [
        ModelHTTPError.for_category(
            kind, status_code=status, model_name="small", body=body
        )
    ]
    await server.turn(folder)
    paused = server.events[-1]
    assert isinstance(paused, AgentPaused)
    assert paused.data.reason == "money"
    assert paused.data.message.text == (
        f"The model did not answer. The status was {status} ({paused.data.error})."
    )


async def test_an_answer_that_the_provider_stopped_is_no_result(folder: Path) -> None:
    server = Server()
    half = ModelResponse([TextPart("Half")], finish_reason="content_filter")
    server.answers = [half]
    await server.turn(folder)
    # A later worker finds the stored answer and does not take it either.
    for number in (1, 2):
        failed = server.events[-1]
        assert isinstance(failed, AgentFailed)
        assert failed.data.error == "AnswerStoppedError"
        assert "stopped the answer before its end" in failed.data.message.text
        if number == 1:
            await server.turn(folder, 2)
    assert len(server.asked_with) == 1


@pytest.mark.parametrize(
    "part",
    [
        TextPart("It says wor"),
        ToolCallPart("read_file", '{"path": "a.t', tool_call_id="a"),
        ThinkingPart("Let me see"),
    ],
)
@pytest.mark.parametrize("lost", [False, True])
async def test_an_answer_that_is_cut_off_fails_the_agent_with_the_reason(
    part: TextPart | ToolCallPart | ThinkingPart, lost: bool, folder: Path
) -> None:
    server = Server()
    server.answers = [ModelResponse([part], usage=USAGE, finish_reason="length")]
    if lost:
        # The worker is lost before it can say so. The next one does not ask again.
        def lose(event: Event) -> None:
            if event.kind == "model_responded":
                raise ServerConnectionError("lost")

        server.before_event = lose
        with pytest.raises(ServerConnectionError):
            await server.turn(folder)
        server.before_event = lambda event: None
    await server.turn(folder, 2 if lost else 1)
    failed = server.events[-1]
    assert isinstance(failed, AgentFailed)
    said = failed.data.message.text
    assert "cut off after 5 tokens" in said
    assert "max_output" in said
    assert len(server.asked_with) == 1

"""An agent whose history has become long goes on with a summary of it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.exceptions import (
    ModelContextWindowExceededError,
    ModelHTTPError,
    ModelQuotaExceededError,
)
from pydantic_ai.messages import (
    BinaryImage,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.beginnings import (
    AnsweredQuestion,
    BeginAnew,
    NewBeginning,
)
from benethos_officina_common.messaging.chats import Said, Talk
from benethos_officina_common.messaging.console import Done
from benethos_officina_common.messaging.event_data import AgentCompactedData
from benethos_officina_common.messaging.events import (
    AgentCompacted,
    AgentFinished,
    AgentPaused,
    CompactionFailed,
    Event,
    ModelRequested,
    ModelResponded,
)
from benethos_officina_common.messaging.memory import AskMemory
from benethos_officina_common.messaging.outcomes import Checked
from benethos_officina_common.messaging.turns import (
    Briefing,
    CompactionWish,
    PersonMessage,
    Step,
    StepStored,
)
from benethos_officina_worker.reading.program import pictures
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns import compacting
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.attachments import AttachmentsOfAgent
from benethos_officina_worker.turns.beginning import beginning_for
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.size import (
    MOST_FIELDS,
    next_size,
    size_of,
    without_newest_results,
)
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given

LIMIT = 1_000
TOO_LARGE = ModelHTTPError.for_category(
    ModelContextWindowExceededError, status_code=400, model_name="small"
)
TIME = datetime(2026, 12, 28, 9, tzinfo=UTC)
POINT = {
    "kind": "fact",
    "text": "The fee is rounded up.",
    "reason": "Two tests depend on it.",
    "line": "Read before you change a fee.",
    "evidence": [{"sort": "file", "text": "fees.py:12"}],
}
READER = AgentType(
    name="reader",
    description="Reads files.",
    model="small",
    tools=("read_file", "mark_point"),
    spawns=(),
    instructions="Read what the task needs.",
    memory="all",
)


def _said(text: str, tokens: int = 10) -> ModelResponse:
    return ModelResponse([TextPart(text)], usage=RequestUsage(input_tokens=tokens))


def _calls(tool: str, tokens: int = 10, **given: Any) -> ModelResponse:
    call = ToolCallPart(tool, given, tool_call_id=uuid4().hex)
    return ModelResponse([call], usage=RequestUsage(input_tokens=tokens))


def _reads(tokens: int) -> ModelResponse:
    return _calls("read_file", tokens, path="a.txt")


class Server:
    """Keeps the steps and events of one agent and answers for its model."""

    def __init__(self, *answers: ModelResponse | Exception) -> None:
        self.answers = list(answers)
        self.steps: list[Step] = []
        self.events: list[Event] = []
        self.asked: list[tuple[list[ModelMessage], AgentInfo]] = []
        self.memory: list[AskMemory] = []
        self.new = given(
            NewBeginning,
            today="Monday, 2026-12-28 (UTC)",
            from_memory=None,
            console=None,
            messages=(),
            answers=(),
            left_out=0,
        )
        self.waiting: Messages = ()
        self.wish: CompactionWish | None = None
        self.met: list[UUID] = []
        self.away = False

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.asked.append((list(messages), info))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def ask_memory(self, request: AskMemory) -> Done:
        self.memory.append(request)
        return Done(text="Point 1 is marked.")

    async def begin_anew(self, request: BeginAnew) -> NewBeginning:
        if self.away:
            raise ServerConnectionError("gone")
        return self.new

    async def _store(
        self, step: Step, takes: Messages, meets: UUID | None
    ) -> StepStored:
        assert step.number == len(self.steps) + 1
        self.steps.append(step)
        if meets is not None:
            self.met.append(meets)
            self.wish = None
        return StepStored(messages=self.waiting, wish=self.wish)

    async def _report(self, event: Event) -> None:
        self.events.append(event)

    async def turn(self, folder: Path, **fields: Any) -> list[Event]:
        """Work through a turn and return its events."""
        marks = [one.number for one in self.steps if one.sort == "mark"]
        newest = marks[-1] if marks else 0
        known = {
            "turn": 1,
            "went_on": None,
            "type": READER,
            "task": "Read a.txt.",
            "project_id": None,
            "instructions": None,
            "record": None,
            "thread_branch": None,
            "lacks_repository": False,
            "last_step": len(self.steps),
            "newest_mark": newest,
            "last_seq": len(self.events),
            "confirm_within": 30,
            "max_requests": 50,
            "spawns": (),
            "workflows": (),
            "workflow": None,
            "check": None,
            "results": None,
            "console": None,
            "messages": (),
            "wish": self.wish,
        }
        briefing = given(Briefing, **known | fields)
        before, agent_id = len(self.events), uuid4()
        server: Any = self
        attachments = AttachmentsOfAgent(briefing, server, agent_id)
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self._answer)),
            briefing,
            Conversation(
                self.steps[max(newest - 1, 0) :],
                self._store,
                briefing.messages,
                briefing.wish,
            ),
            PlaceOfAgent(
                reading_of(folder),
                uuid4(),
                Tree(server, agent_id, briefing.turn),
            ),
            Reporter(uuid4(), agent_id, briefing.turn, before, self._report),
            None,
            beginning_for(briefing, server, agent_id, attachments),
        )
        return self.events[before:]

    def compacted(self) -> AgentCompactedData:
        (event,) = (one for one in self.events if isinstance(one, AgentCompacted))
        return event.data

    def failed(self) -> CompactionFailed:
        (event,) = (one for one in self.events if isinstance(one, CompactionFailed))
        return event

    def last_said(self, number: int) -> str:
        """Return the last text that a request had."""
        message = self.asked[number][0][-1]
        assert isinstance(message, ModelRequest)
        return str(message.parts[-1].content)

    @property
    def purposes(self) -> list[str | None]:
        asked = [one for one in self.events if isinstance(one, ModelRequested)]
        assert [one.data.request for one in asked] == list(range(1, len(asked) + 1))
        return [one.data.purpose for one in asked]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "a.txt").write_text("words")
    return tmp_path


@pytest.fixture(autouse=True)
def limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compacting, "compact_at", lambda _: LIMIT)


async def test_an_agent_goes_on_with_its_summary(folder: Path) -> None:
    server = Server(
        _reads(LIMIT),
        _calls("mark_point", 1_100, **POINT),
        _said("done", 1_200),
        _said("It says words.", 1_300),
        _said("The answer.", 400),
    )
    events = await server.turn(folder)
    sorts = [one.sort for one in server.steps]
    # The request with the result is a part of the history that the summary is of.
    assert sorts == ["message"] * 3 + ["compaction"] * 6 + ["mark", "message"]
    assert server.purposes == [None, "points", "points", "summary", None]
    history, asked = server.asked[0][0], server.asked[1][0]
    assert asked[0].parts == history[0].parts
    assert "Mark now with the tools" in server.last_said(1)
    assert "Write the summary now" in server.last_said(3)
    (begin,) = server.asked[4][0]
    (part,) = begin.parts
    text = str(part.content)
    assert text.startswith("Today is Monday, 2026-12-28 (UTC).")
    assert "This is your task:\n\nRead a.txt." in text
    assert "\n\n> It says words.\n\n" in text
    assert text.endswith("Go on where the summary ends.")
    kinds = [one.kind for one in events]
    assert kinds.index("agent_compacted") < kinds.index("agent_finished")
    data = server.compacted()
    assert data.context_tokens > LIMIT
    assert (data.asked_by, data.keep) == ("limit", None)
    assert data.summary.text == "It says words."
    assert (data.requests, data.input_tokens) == (3, 3_600)
    # The next one waits until the history has grown.
    sizes = [one.data.compacts_at for one in events if isinstance(one, ModelResponded)]
    assert sizes == [LIMIT] * 5
    finished: Any = events[-1].data
    assert (finished.requests, finished.input_tokens) == (5, 5_000)
    # The point belongs to the answer that marked it.
    (call,) = server.memory
    assert (call.step, server.steps[call.step - 1].sort) == (5, "compaction")


async def test_a_later_turn_begins_with_the_mark(folder: Path) -> None:
    server = Server(_reads(LIMIT), _said("done"), _said("It says words."))
    server.answers.append(_said("The answer."))
    await server.turn(folder)
    server.steps.pop()
    server.answers = [_said("Another answer.")]
    server.asked.clear()
    (*_, finished) = await server.turn(folder, went_on="worker_lost", turn=2)
    assert finished.kind == "agent_finished"
    ((messages, _),) = server.asked
    assert len(messages) == 1


async def test_a_worker_that_is_lost_on_the_way_leaves_no_mark(folder: Path) -> None:
    server = Server(_reads(LIMIT), _said("done"))
    server.away = True
    with pytest.raises(ServerConnectionError):
        await server.turn(folder)
    assert [one.sort for one in server.steps][-1] == "compaction"
    # The next one begins it again. What was said in between is not in the history.
    server.away, server.answers = False, [_said("done"), _said("Words."), _said("End.")]
    server.asked.clear()
    await server.turn(folder, went_on="worker_lost", turn=2)
    assert len(server.asked[0][0]) == 3
    assert server.compacted().summary.text == "Words."


async def test_what_persons_and_others_said_stays_whole(folder: Path) -> None:
    server = Server(_reads(LIMIT), _said("done"), _said("Words."), _said("End."))
    message = PersonMessage(id=uuid4(), text="Look at b.txt.\nThen stop.", time=TIME)
    server.new = NewBeginning(
        today="Monday",
        from_memory="- 7, fact: Cars.",
        console=None,
        messages=(message,),
        answers=(AnsweredQuestion(call_id="q", question="Which?", answer="Both."),),
        left_out=3,
        own_points="- 9, fact: Mine.",
        numbers=(9,),
        undecided="- 8, fact: From below.",
    )
    await server.turn(folder)
    assert "3 of the oldest" in server.last_said(2)
    text = server.last_said(3)
    for one in (
        "> - 7, fact: Cars.",
        "2026-12-28 09:00 UTC: Look at b.txt.\nThen stop.",
        "Your question: Which?\nThe answer: Both.",
        "- 9, fact: Mine.",
        "- 8, fact: From below.",
    ):
        assert one in text
    data = server.compacted()
    assert (data.messages, data.answers, data.points) == ((message.id,), ("q",), (9,))


async def test_a_wish_of_a_person_comes_before_the_limit(folder: Path) -> None:
    server = Server(_reads(5), _said("done"), _said("Words."), _said("End."))
    server.wish = CompactionWish(id=uuid4(), keep="The prices.", time=TIME)
    wish = server.wish
    await server.turn(folder)
    # The first request comes before it, since there is nothing to compact yet.
    assert server.purposes == [None, "points", "summary", None]
    assert server.last_said(2).endswith("keep this in it:\nThe prices.")
    assert set(server.met) == {wish.id}
    data = server.compacted()
    assert (data.asked_by, data.keep) == ("person", "The prices.")


async def test_every_later_summary_keeps_what_a_person_asked_for(
    folder: Path,
) -> None:
    asked = (_reads(5), _said("done"), _said("Words."))
    # The first answer behind a mark says how large the history is then.
    due = (_reads(5), _reads(LIMIT), _said("done"), _said("Words."))
    gone = ServerConnectionError("gone")
    server = Server(
        *(*asked, *due, gone),
        *(*due, gone),
        *(*asked, *due, _said("End.")),
    )

    def wishes(keep: str | None) -> CompactionWish:
        return CompactionWish(id=uuid4(), keep=keep, time=TIME)

    server.wish = wishes("The prices.")
    # Another worker knows it from the mark.
    for _ in range(2):
        with pytest.raises(ServerConnectionError):
            await server.turn(folder)
    # A person who asks once more without any words takes the old ones away.
    server.wish = wishes(None)
    await server.turn(folder)

    marks = [one.data for one in server.events if isinstance(one, AgentCompacted)]
    assert [(one.asked_by, one.keep) for one in marks] == [
        ("person", "The prices."),
        ("limit", "The prices."),
        ("limit", "The prices."),
        ("person", None),
        ("limit", None),
    ]
    requests = [server.last_said(at) for at in range(len(server.asked))]
    summaries = [one for one in requests if "Write the summary now" in one]
    kept = [one.endswith("keep this in it:\nThe prices.") for one in summaries]
    assert kept == [True, True, True, False, False]
    assert not any("asks you to keep" in one for one in summaries[3:])


async def test_other_tools_wait_until_after_the_summary(folder: Path) -> None:
    server = Server(
        _reads(LIMIT), _reads(5), _said("done"), _said("Words."), _said("End.")
    )
    await server.turn(folder)
    messages = server.asked[2][0]
    (result,) = messages[-1].parts
    assert isinstance(result, ToolReturnPart)
    assert result.outcome == "failed"
    assert "Nothing was done" in str(result.content)
    assert server.compacted().requests == 3


async def test_no_summary_comes_when_an_agent_calls_tools_alone(folder: Path) -> None:
    server = Server(_reads(LIMIT), *[_reads(5) for _ in range(6)], _said("End."))
    (*_, finished) = await server.turn(folder)
    assert finished.kind == "agent_finished"
    assert server.purposes == [None, *["points"] * 4, *["summary"] * 2, None]
    failed = server.failed().data
    assert failed.reason.text == "The model wrote no summary."
    assert failed.next_at is not None
    assert failed.next_at > LIMIT + LIMIT // 10
    # The history is as it was, without what was said on the way.
    assert len(server.asked[-1][0]) == 3


async def test_after_a_failure_the_history_grows_before_the_next_try(
    folder: Path,
) -> None:
    server = Server(_reads(LIMIT), _said("done"), _said(""), _reads(1_010))
    server.answers += [_reads(1_200), _said("done"), _said("Words."), _said("End.")]
    await server.turn(folder)
    assert server.purposes == [
        None,
        "points",
        "summary",
        None,
        None,
        "points",
        "summary",
        None,
    ]
    assert server.compacted().summary.text == "Words."


@pytest.mark.parametrize(
    ("sizes", "taken"),
    [((8_001, 7_000), 7_000), ((8_001, 16_000), 16_000), ((20_000, 16_001), None)],
)
async def test_a_summary_that_is_too_long_is_asked_for_once_more(
    sizes: tuple[int, int], taken: int | None, folder: Path
) -> None:
    server = Server(_reads(LIMIT), _said("done"))
    server.answers += [*(_said("a" * size) for size in sizes), _said("End.")]
    await server.turn(folder)
    assert server.purposes == [None, "points", "summary", "shorter_summary", None]
    assert "Your summary has" in server.last_said(3)
    if taken is None:
        assert "16,001 characters" in server.failed().data.reason.text
        return
    text = server.last_said(4)
    assert f"> {'a' * taken}\n" in text


async def test_an_agent_without_a_memory_writes_its_summary_at_once(
    folder: Path,
) -> None:
    kind = READER.model_copy(update={"tools": ("read_file",), "memory": "none"})
    server = Server(_reads(LIMIT), _said("Words."), _said("End."))
    await server.turn(folder, type=kind)
    assert server.purposes == [None, "summary", None]
    assert "Your history has become long" in server.last_said(1)


async def test_an_agent_that_ends_by_a_tool_can_write_a_summary(folder: Path) -> None:
    server = Server(_reads(LIMIT), _said("done"), _said("Words."))
    server.answers.append(_calls("end_check", verdict="yes", reason="It fits."))
    await server.turn(folder, ends="check")
    allowed = [info.allow_text_output for _, info in server.asked]
    assert allowed == [False, True, True, False]
    # The tools stay the same, so that the cache of the provider holds.
    tools = [[one.name for one in info.output_tools] for _, info in server.asked]
    assert tools == [["end_check"]] * 4


async def test_nothing_is_compacted_between_an_answer_and_its_repetition(
    folder: Path,
) -> None:
    tools = (*READER.tools, "take_in_point")
    kind = READER.model_copy(update={"tools": tools})
    server = Server(
        _reads(10),
        _said("THE ANSWER", 2 * LIMIT),
        _said("THE ANSWER again", 2 * LIMIT),
    )
    events = await server.turn(folder, type=kind)
    kinds = [one.kind for one in events]
    assert "agent_reminded" in kinds
    assert "agent_compacted" not in kinds
    last = events[-1]
    assert isinstance(last, AgentFinished)
    assert last.data.result.text == "THE ANSWER again"
    # The model saw both when it was asked for the last time.
    said = str(server.asked[-1][0])
    assert "THE ANSWER" in said
    assert "Point 1 is marked." in said


async def test_a_text_is_no_end_for_an_agent_that_ends_by_a_tool(folder: Path) -> None:
    server = Server(_said("I think it is fine."))
    server.answers.append(_calls("end_check", verdict="no", reason="A test is gone."))
    whole = server.turn

    # The worker is lost right after the text was stored.
    async def lost(step: Step, *_: Any) -> StepStored:
        if len(server.steps) == 2:
            raise ServerConnectionError("lost")
        return await store(step, *_)

    store = server._store
    server._store = lost  # type: ignore[method-assign]
    with pytest.raises(ServerConnectionError):
        await whole(folder, ends="check")
    assert [one.kind for one in server.events][-1] != "agent_finished"
    server._store = store  # type: ignore[method-assign]
    (*_, finished) = await whole(folder, ends="check", went_on="worker_lost", turn=2)
    assert isinstance(finished, AgentFinished)
    assert isinstance(finished.data.outcome, Checked)
    assert finished.data.outcome.verdict == "no"
    assert len(server.asked) == 2


async def test_the_requests_of_a_compaction_do_not_use_up_those_of_a_turn(
    folder: Path,
) -> None:
    server = Server(_reads(LIMIT), _said("done"), _said("Words."), _said("End."))
    (*_, last) = await server.turn(folder, max_requests=2)
    assert last.kind == "agent_finished"
    server = Server(_reads(LIMIT), _said("done"), _said("Words."), _reads(5))
    (*_, last) = await server.turn(folder, max_requests=2)
    failed: Any = last.data
    assert "request_limit of 2" in failed.message.text


async def test_a_request_that_was_too_large_is_asked_again_without_its_results(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(compacting, "compact_at", lambda _: 100_000)
    (folder / "a.txt").write_text("word " * 2_000)
    server = Server(_reads(5), TOO_LARGE, _said("done"), _said("Words."), _said("End."))
    (*_, finished) = await server.turn(folder)
    assert finished.kind == "agent_finished"
    # The request that was refused has no answer, so the next one has its number.
    asked = [one for one in server.events if isinstance(one, ModelRequested)]
    purposes = [(one.data.request, one.data.purpose) for one in asked]
    assert purposes == [(1, None), (2, None), (2, "points"), (3, "summary"), (4, None)]
    result = server.asked[2][0][2].parts[0]
    assert isinstance(result, ToolReturnPart)
    assert result.content == "[This result is too large. It is left out here.]"
    assert '- read_file: {"path":"a.txt"}\n\nGo on' in server.last_said(4)
    data = server.compacted()
    assert (data.asked_by, len(data.left_out)) == ("too_large", 1)


async def test_an_agent_fails_when_its_model_refuses_the_summary_too(
    folder: Path,
) -> None:
    refused = ModelHTTPError(400, "small", {"message": "made-up-value"})
    server = Server(_reads(5), TOO_LARGE, refused)
    (*_, last) = await server.turn(folder)
    assert last.kind == "agent_failed"
    reason = server.failed().data.reason.text
    assert reason == "The model did not answer. The status was 400 (ModelHTTPError)."
    assert server.failed().data.asked_by == "too_large"
    # There is nothing to compact before the first answer.
    server = Server(TOO_LARGE)
    (*_, last) = await server.turn(folder)
    assert last.kind == "agent_failed"
    assert not any(isinstance(one, CompactionFailed) for one in server.events)


async def test_an_agent_pauses_when_its_summary_meets_trouble_with_the_gateway(
    folder: Path,
) -> None:
    spent = ModelHTTPError.for_category(
        ModelQuotaExceededError, status_code=402, model_name="small"
    )
    server = Server(_reads(5), TOO_LARGE, spent)
    (*_, last) = await server.turn(folder)
    assert isinstance(last, AgentPaused)
    assert last.data.reason == "money"
    assert server.failed().data.asked_by == "too_large"
    # The same request is refused again, and the summary can be written now.
    server.answers = [TOO_LARGE, _said("done"), _said("Words."), _said("End.")]
    (*_, last) = await server.turn(folder, turn=2, went_on="pause_over")
    assert last.kind == "agent_finished"
    assert server.compacted().asked_by == "too_large"


def test_a_small_result_stays_beside_a_large_one() -> None:
    calls = [ToolCallPart("read_file", {"path": one}, one) for one in ("a", "b")]
    small, large = (
        ToolReturnPart("read_file", "a" * size, call.tool_call_id)
        for call, size in zip(calls, (30, 9_000), strict=True)
    )
    history = [ModelRequest([]), ModelResponse(calls), ModelRequest([small, large])]
    messages, left_out = without_newest_results(history)
    assert left_out == [calls[1]]
    assert messages[:2] == history[:2]
    assert messages[2].parts[0] == small
    assert messages[2].parts[1] != large
    alone = [*history[:2], ModelRequest([small])]
    assert without_newest_results(alone)[1] == [calls[0]]


def test_the_next_size_keeps_a_distance() -> None:
    assert next_size(1_000, None, None) == 1_000
    assert next_size(1_000, 700, None) == 1_000
    assert next_size(1_000, 900, None) == 1_150
    assert next_size(1_000, 900, 1_150) == 1_250


def test_the_size_counts_what_came_since_the_last_answer() -> None:
    usage = RequestUsage(input_tokens=100, output_tokens=20)
    answer = ModelResponse([TextPart("a" * 90)], usage=usage)
    text = ModelRequest([UserPromptPart("a" * 90)])
    assert size_of([]) == 0
    assert size_of([text, answer]) == 120
    assert size_of([text, answer, text]) == 150
    picture = BinaryImage(b"a" * 90_000, media_type="image/png")
    shown = ModelRequest([ToolReturnPart("read_file", ["a" * 30, picture], "1")])
    assert 0 <= size_of([answer, shown]) - 120 - MOST_FIELDS - 10 < 5
    assert pictures.MOST_FIELDS == MOST_FIELDS


async def test_the_talk_of_a_chat_stays_in_front(folder: Path) -> None:
    said = (Said(by="person", text="One"), Said(by="agent", text="First"))
    talk = Talk(said=said)
    server = Server(
        _reads(LIMIT), _said("Kept."), _said("I read a.txt."), _said("Done.")
    )
    events = await server.turn(folder, talk=talk, task="Two")
    assert events[-1].kind == "agent_finished"
    first = [message.parts[-1].content for message in server.asked[0][0][:2]]
    assert first == ["One", "First"]
    for messages, _ in server.asked:
        assert [one.parts[-1].content for one in messages[:2]] == first
    # The summary stands behind the text of the person, and no step holds the talk.
    begins = str(server.asked[-1][0][2].parts[0].content)
    assert begins.startswith("Two")
    assert "I read a.txt." in str(server.asked[-1][0][2])
    assert not any(b"First" in step.message for step in server.steps)


async def test_a_run_that_folds_begins_nothing_anew() -> None:
    console: Any = type("Folds", (), {"console": type("Console", (), {"folds": True})})
    talk = Talk(said=(Said(by="person", text="One"),), folds_to_size=4_000)
    chat: Any = type("Folds", (), {"console": None, "talk": talk})
    nobody: Callable[..., Any] | Any = None
    for folds in (console, chat):
        assert beginning_for(folds, nobody, uuid4(), nobody) is None


def _told(server: Server, number: int) -> str:
    """Return the instructions that a request had in front."""
    return str(server.asked[number][1].instructions)


def _behind(server: Server, number: int) -> str:
    """Return every text of a person or of the system in a request."""
    return "\n".join(
        str(part.content)
        for message in server.asked[number][0]
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    )


async def test_changed_instructions_are_told_behind_the_history(folder: Path) -> None:
    waits = _calls("read_file", path="a.txt")
    server = Server(waits, _said("One."), _said("Two."), _said("Three."))
    await server.turn(folder, instructions="Write English.")
    assert len(server.steps) == 4
    asks = PersonMessage(id=uuid4(), text="And now?", time=TIME)
    server.waiting = ()
    for turn, project in ((2, "Write German."), (3, "Write German.")):
        given: dict[str, Any] = {"instructions": project, "messages": (asks,)}
        await server.turn(folder, turn=turn, **given)
        asks = asks.model_copy(update={"id": uuid4(), "text": "And then?"})
    # What stands in front is the same each time, so the thinking and the cache hold.
    assert len({_told(server, number) for number in range(4)}) == 1
    assert "Write English." in _told(server, 0)
    assert "Write German." not in _behind(server, 1)
    # The later turn reads it in the history. It is not told again.
    for number in (2, 3):
        assert _behind(server, number).count("Write German.") == 1


async def test_changed_rules_for_all_projects_are_told_alone(folder: Path) -> None:
    server = Server(_said("One."), _said("Two."))
    held: dict[str, Any] = {"instructions": "Write English.", "writing_rules": "Brief."}
    await server.turn(folder, **held)
    asks = PersonMessage(id=uuid4(), text="And now?", time=TIME)
    changed = held | {"writing_rules": "Be thorough.", "answer_language": "German"}
    await server.turn(folder, turn=2, messages=(asks,), **changed)
    assert _told(server, 1) == _told(server, 0)
    assert "Brief." in _told(server, 0)
    told = _behind(server, 1)
    assert "Be thorough." in told and "in this language" in told
    # What did not change is not told again.
    assert "Write English." not in told


async def test_a_changed_text_of_the_user_is_told_alone(folder: Path) -> None:
    server = Server(_said("One."), _said("Two."))
    held: dict[str, Any] = {"instructions": "Write English.", "own_text": "No tables."}
    await server.turn(folder, **held)
    asks = PersonMessage(id=uuid4(), text="And now?", time=TIME)
    changed = held | {"own_text": "Use tables."}
    await server.turn(folder, turn=2, messages=(asks,), **changed)
    assert _told(server, 1) == _told(server, 0)
    told = _behind(server, 1)
    assert "Use tables." in told
    assert "Write English." not in told


async def test_instructions_that_are_taken_away_no_longer_hold(folder: Path) -> None:
    server = Server(_said("One."), _said("Two."))
    await server.turn(folder, instructions="Write English.")
    asks = PersonMessage(id=uuid4(), text="And now?", time=TIME)
    await server.turn(folder, turn=2, messages=(asks,))
    assert _told(server, 1) == _told(server, 0)
    assert "withdrawn" in _behind(server, 1)


async def test_a_lost_worker_does_not_lose_the_change(folder: Path) -> None:
    lost = ServerConnectionError("gone")
    server = Server(_said("One."), lost, _said("Two."))
    await server.turn(folder, instructions="Write English.")
    asks = PersonMessage(id=uuid4(), text="And now?", time=TIME)
    with pytest.raises(ServerConnectionError):
        await server.turn(
            folder, turn=2, instructions="Write German.", messages=(asks,)
        )
    await server.turn(
        folder, turn=3, went_on="worker_lost", instructions="Write German."
    )
    assert _told(server, 2) == _told(server, 0)
    assert _behind(server, 2).count("Write German.") == 1


async def test_behind_a_mark_the_new_instructions_stand_in_front(folder: Path) -> None:
    server = Server(_reads(LIMIT), ServerConnectionError("gone"))
    with pytest.raises(ServerConnectionError):
        await server.turn(folder, instructions="Write English.")
    server.answers = [_said("done"), _said("It says words."), _said("One.", 400)]
    server.answers.append(_said("Two.", 400))
    await server.turn(
        folder, turn=2, went_on="worker_lost", instructions="Write German."
    )
    # The requests of the compaction keep the old ones in front.
    assert _told(server, 2) == _told(server, 3) == _told(server, 0)
    assert "Write German." in _behind(server, 3)
    assert "Write German." in _told(server, 4)
    assert "Write English." not in _told(server, 4) + _behind(server, 4)
    # The next turn reads the same from its steps.
    asks = PersonMessage(id=uuid4(), text="And now?", time=TIME)
    given: dict[str, Any] = {"instructions": "Write German.", "messages": (asks,)}
    await server.turn(folder, turn=3, **given)
    assert _told(server, 5) == _told(server, 4)
    assert "Write German." not in _behind(server, 5)

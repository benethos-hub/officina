"""A history that was compacted begins with its mark, and nothing of it is lost."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.usage import RequestUsage

from benethos_officina_common.messaging.turns import Step, StepSort, StepStored
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.known import NOTE, Known
from benethos_officina_worker.turns.marks import Mark, MarkError, mark_with
from given_messages import given

BEGAN = datetime(2026, 12, 28, 9, tzinfo=UTC)
BEGINS_WITH = ModelRequest([UserPromptPart("The task, shortened.", timestamp=BEGAN)])


def _answer(*parts: Any) -> ModelResponse:
    usage = RequestUsage(input_tokens=10, output_tokens=5)
    return ModelResponse(parts=list(parts), usage=usage)


def _call(tool: str, call_id: str, **given: str) -> list[ModelMessage]:
    result = ToolReturnPart(tool, "done", call_id, metadata={"versions": {"a.md": 2}})
    return [_answer(ToolCallPart(tool, given, call_id)), ModelRequest([result])]


class Server:
    """Holds the steps of one agent and gives them out from the newest mark on."""

    def __init__(self) -> None:
        self.steps: list[Step] = []

    def add(self, message: ModelMessage, sort: StepSort = "message") -> None:
        data = ModelMessagesTypeAdapter.dump_json([message])
        self.steps.append(Step(number=len(self.steps) + 1, sort=sort, message=data))

    def mark(self, mark: Mark) -> None:
        data = mark.model_dump_json().encode()
        self.steps.append(Step(number=len(self.steps) + 1, sort="mark", message=data))

    async def _store(
        self, step: Step, takes: Messages, meets: UUID | None = None
    ) -> StepStored:
        assert step.number == len(self.steps) + 1
        self.steps.append(step)
        return given(StepStored, messages=())

    def conversation(self) -> Conversation:
        marks = [one.number for one in self.steps if one.sort == "mark"]
        first = marks[-1] - 1 if marks else 0
        return Conversation(self.steps[first:], self._store)


@pytest.fixture
def server() -> Server:
    server = Server()
    server.add(ModelRequest([UserPromptPart("The task.", timestamp=BEGAN)]))
    for one in _call("save_result", "1", path="plan.md", place="temp"):
        server.add(one)
    for one in _call("load_skill", "2", name="word-document"):
        server.add(one)
    return server


def _mark_of(server: Server) -> Mark:
    return mark_with(BEGINS_WITH, "A summary.", server.conversation().known)


async def test_a_history_begins_with_its_mark(server: Server) -> None:
    before = server.conversation()
    assert (len(before.messages), before.last_response) == (5, 4)
    server.mark(_mark_of(server))
    conversation = server.conversation()
    assert conversation.messages == [BEGINS_WITH]
    assert (conversation.last_response, conversation.open_calls) == (0, [])
    assert conversation.known == before.known
    # The next step follows the mark, and its number is that of the store.
    await conversation.add(_answer(ToolCallPart("read_file", {}, "3")))
    assert (server.steps[-1].number, conversation.last_response) == (7, 7)
    await conversation.add_request(ModelRequest([ToolReturnPart("read_file", "", "3")]))
    assert (server.steps[-1].number, conversation.last_response) == (8, 7)
    assert conversation.requests == 3
    assert server.conversation().messages == conversation.messages


def test_a_mark_holds_what_code_needs_from_the_steps_before(server: Server) -> None:
    first = server.conversation().known
    assert first == Known(
        began=BEGAN.timestamp(),
        saved=(("temp", "plan.md"),),
        skills=("word-document",),
        versions={"a.md": 2},
        answers=2,
        requests=2,
        input_tokens=20,
        output_tokens=10,
    )
    server.mark(_mark_of(server))
    for one in _call("fetch_project_file", "3", name="fees.csv"):
        server.add(one)
    server.add(ModelRequest([UserPromptPart(f"{NOTE} You have not saved these:")]))
    # A second mark adds to the first.
    server.mark(_mark_of(server))
    known = server.conversation().known
    assert (known.began, known.saved, known.skills) == (
        first.began,
        first.saved,
        first.skills,
    )
    assert (known.fetched, known.reminded) == (("fees.csv",), True)
    assert (known.requests, known.input_tokens, known.output_tokens) == (3, 30, 15)
    assert server.conversation().was_reminded


async def test_what_belongs_to_a_failed_compaction_is_left_out(server: Server) -> None:
    messages = server.conversation().messages
    server.add(ModelRequest([UserPromptPart(f"{NOTE} Shorten.")]), "compaction")
    server.add(_answer(TextPart("Half a summary.")), "compaction")
    conversation = server.conversation()
    assert conversation.messages == messages
    assert (conversation.last_response, conversation.has_answered) == (4, False)
    assert not conversation.was_reminded
    # It was paid for. It is no request that the agent made for its task.
    known = conversation.known
    assert (known.answers, known.requests, known.input_tokens) == (2, 3, 30)
    assert conversation.requests == 3
    await conversation.add(_answer(TextPart("Done.")))
    assert (server.steps[-1].number, conversation.last_response) == (8, 8)


def test_a_mark_from_a_later_version_can_be_read(server: Server) -> None:
    mark = _mark_of(server)
    more = mark.model_dump() | {"mood": "good"}
    assert Mark.model_validate(more) == mark
    with pytest.raises(ValidationError):
        Mark.model_validate({"summary": "A summary."})


def test_a_mark_with_an_answer_is_refused() -> None:
    data = ModelMessagesTypeAdapter.dump_json([_answer(TextPart("Done."))])
    mark = Mark(begins_with=data.decode(), summary="", known=Known())
    with pytest.raises(MarkError):
        _ = mark.message

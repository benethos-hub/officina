"""What the design relies on in Pydantic AI: a run that is broken off goes on.

These tests hold the behaviour of the library, not code of this project. A
new version that changes it fails here first.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TypeAlias

import pytest
from pydantic_ai import (
    Agent,
    CallDeferred,
    DeferredToolRequests,
    DeferredToolResults,
    RunContext,
)
from pydantic_ai.conversation import Conversation
from pydantic_ai.conversation_store import (
    ConversationEntry,
    ConversationRecord,
    ConversationStore,
)
from pydantic_ai.exceptions import UserError
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    ModelResponsePart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_graph import End

Output: TypeAlias = str | DeferredToolRequests


@dataclass
class Played:
    """An agent whose model answers from a script, and what happened to it."""

    answers: list[list[ModelResponsePart]]
    called: list[str] = field(default_factory=list)
    asked_with: list[list[ModelMessage]] = field(default_factory=list)

    def agent(self) -> Agent[None, Output]:
        agent = Agent(
            FunctionModel(self._answer),
            output_type=[str, DeferredToolRequests],
            instructions="Be brief.",
        )

        @agent.tool
        def look(context: RunContext[None], at: str) -> str:
            self.called.append(str(context.tool_call_id))
            return f"saw {at}"

        @agent.tool
        def wait_for(context: RunContext[None], what: str) -> str:
            self.called.append(str(context.tool_call_id))
            raise CallDeferred

        return agent

    def _answer(self, messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        self.asked_with.append(list(messages))
        return ModelResponse(parts=self.answers.pop(0))


def look(call_id: str) -> ToolCallPart:
    return ToolCallPart("look", {"at": call_id}, tool_call_id=call_id)


def wait_for(call_id: str) -> ToolCallPart:
    return ToolCallPart("wait_for", {"what": call_id}, tool_call_id=call_id)


def results(message: ModelMessage) -> dict[str, object]:
    return {
        part.tool_call_id: part.content
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }


async def _finished_run() -> list[ModelMessage]:
    """A request, a call, its result and the last answer."""
    played = Played([[look("a")], [TextPart("done")]])
    return (await played.agent().run("go")).all_messages()


async def _waiting_run() -> list[ModelMessage]:
    """One answer with three calls. Two of them wait."""
    played = Played([[wait_for("w1"), look("a"), wait_for("w2")]])
    result = await played.agent().run("go")
    assert isinstance(result.output, DeferredToolRequests)
    assert [call.tool_call_id for call in result.output.calls] == ["w1", "w2"]
    return result.all_messages()


def _both() -> DeferredToolResults:
    return DeferredToolResults(calls={"w1": "first", "w2": "second"})


@pytest.mark.parametrize("stored", [1, 3])
async def test_after_a_request_the_model_is_asked_next(stored: int) -> None:
    messages = (await _finished_run())[:stored]
    played = Played([[TextPart("went on")]])
    result = await played.agent().run(message_history=messages)
    assert result.output == "went on"
    assert played.called == []
    assert len(played.asked_with[0]) == stored


async def test_after_an_answer_with_calls_the_tools_are_called_next() -> None:
    messages = (await _finished_run())[:2]
    played = Played([[TextPart("went on")]])
    result = await played.agent().run(message_history=messages)
    assert played.called == ["a"]
    assert results(played.asked_with[0][-1]) == {"a": "saw a"}
    assert len(result.all_messages()) == 4


async def test_after_the_last_answer_the_model_is_asked_once_more() -> None:
    # This holds for an agent with instructions. So a worker must see for
    # itself that the stored steps are complete.
    messages = await _finished_run()
    played = Played([[TextPart("said it twice")]])
    result = await played.agent().run(message_history=messages)
    assert result.output == "said it twice"
    assert len(played.asked_with) == 1


async def test_a_request_can_be_stored_before_the_model_is_asked() -> None:
    played = Played([[look("a")], [TextPart("done")]])
    stored: list[ModelMessage] = []
    async with played.agent().iter("go") as run:
        node = run.next_node
        while not isinstance(node, End):
            if Agent.is_model_request_node(node):
                # The request is not among the messages of the run yet.
                assert len(run.all_messages()) == len(stored)
                stored.append(node.request)
                assert len(played.asked_with) < len(stored)
            elif Agent.is_call_tools_node(node):
                stored.append(node.model_response)
            node = await run.next(node)
        assert stored == run.all_messages()


async def test_the_first_request_of_a_run_that_goes_on_is_the_stored_one() -> None:
    messages = (await _finished_run())[:3]
    played = Played([[TextPart("went on")]])
    async with played.agent().iter(message_history=messages) as run:
        node = run.next_node
        while not Agent.is_model_request_node(node):
            assert not isinstance(node, End)
            node = await run.next(node)
        # Stored already. A worker must not store it again.
        assert results(node.request) == results(messages[-1])


async def test_a_call_that_waits_ends_the_run_and_keeps_the_other_results() -> None:
    messages = await _waiting_run()
    assert [type(message) for message in messages] == [
        ModelRequest,
        ModelResponse,
        ModelRequest,
    ]
    assert results(messages[-1]) == {"a": "saw a"}


async def test_a_later_run_goes_on_with_the_results_from_outside() -> None:
    messages = await _waiting_run()
    played = Played([[TextPart("went on")]])
    result = await played.agent().run(
        message_history=messages, deferred_tool_results=_both()
    )
    assert result.output == "went on"
    assert played.called == []
    # The model gets the results in the order of its calls.
    assert list(results(played.asked_with[0][-1]).items()) == [
        ("w1", "first"),
        ("a", "saw a"),
        ("w2", "second"),
    ]


@pytest.mark.parametrize(
    ("stored", "given"), [(3, {"w1": "first"}), (2, {"w1": "first", "w2": "second"})]
)
async def test_every_call_of_the_answer_needs_a_result(
    stored: int, given: dict[str, str]
) -> None:
    # Either from outside or stored. So the results that a turn collected
    # before it waits must be stored too.
    messages = (await _waiting_run())[:stored]
    with pytest.raises(UserError, match="for all deferred tool calls"):
        await (
            Played([])
            .agent()
            .run(
                message_history=messages,
                deferred_tool_results=DeferredToolResults(calls=given),
            )
        )


@pytest.mark.parametrize(
    ("stored", "called"), [(2, ["a", "w1", "w2"]), (3, ["w1", "w2"])]
)
async def test_without_results_the_waiting_calls_are_made_again(
    stored: int, called: list[str]
) -> None:
    # With the same ids. What such a call asks for must bear that.
    messages = (await _waiting_run())[:stored]
    played = Played([])
    result = await played.agent().run(message_history=messages)
    assert isinstance(result.output, DeferredToolRequests)
    assert sorted(played.called) == called
    assert len(result.all_messages()) == 3


async def test_two_requests_in_a_row_become_one() -> None:
    # A wait leaves two: the results of the turn and those from outside. The
    # messages of a run that goes on are then fewer than the stored ones.
    messages = await _waiting_run()
    played = Played([[TextPart("went on")]])
    first = await played.agent().run(
        message_history=messages, deferred_tool_results=_both()
    )
    stored = first.all_messages()[:4]
    assert [type(message) for message in stored[2:]] == [ModelRequest, ModelRequest]
    again = Played([[TextPart("went on again")]])
    result = await again.agent().run(message_history=stored)
    assert result.output == "went on again"
    assert again.called == []
    assert len(result.all_messages()) == 4
    assert results(again.asked_with[0][-1]) == {
        "a": "saw a",
        "w1": "first",
        "w2": "second",
    }


async def test_messages_survive_the_way_to_bytes_and_back() -> None:
    played = Played(
        [
            [ThinkingPart("hm", signature="sign"), TextPart("ü\n"), look("a")],
            [wait_for("w1")],
        ]
    )
    messages = (await played.agent().run("go")).all_messages()
    # Each message by itself, as a step is stored.
    for message in messages:
        stored = ModelMessagesTypeAdapter.dump_json([message])
        assert ModelMessagesTypeAdapter.validate_json(stored) == [message]


class _LogOfSaves(ConversationStore):
    """Keeps one conversation and notes the entries of each save."""

    def __init__(self) -> None:
        self.saves: list[int] = []
        self._record: ConversationRecord | None = None
        self._entries: dict[str, ConversationEntry] = {}

    async def read_record(self, conversation_id: str) -> ConversationRecord | None:
        return self._record

    async def write_record(
        self,
        record: ConversationRecord,
        *,
        new_entries: Sequence[ConversationEntry] = (),
        expected_revision: str | None,
    ) -> None:
        self.saves.append(len(new_entries))
        self._record = record
        self._entries.update({entry.id: entry for entry in new_entries})

    async def read_entry(self, entry_id: str) -> ConversationEntry:
        return self._entries[entry_id]

    async def delete_record(
        self, conversation_id: str, *, expected_revision: str
    ) -> None:
        raise NotImplementedError

    async def read_records(
        self, *, scope: str | None = None, limit: int | None = None
    ) -> Sequence[ConversationRecord]:
        raise NotImplementedError


async def test_the_store_of_the_library_does_not_save_between_steps() -> None:
    store = _LogOfSaves()
    played = Played([[look("a")], [TextPart("done")]])
    conversation = Conversation(conversation_id="one")
    result = await played.agent().run("go", conversation=conversation)
    assert store.saves == []
    await store.save(result)
    assert store.saves == [4]


async def test_a_save_between_steps_misses_the_request_that_comes_next() -> None:
    store = _LogOfSaves()
    played = Played([[look("a")], [TextPart("done")]])
    conversation = Conversation(conversation_id="one")
    saved_before_asking: list[int] = []
    async with played.agent().iter("go") as run:
        node = run.next_node
        while not isinstance(node, End):
            node = await run.next(node)
            conversation.messages = list(run.all_messages())
            await store.save(conversation)
            if Agent.is_model_request_node(node):
                saved_before_asking.append(sum(store.saves))
    # The model is asked with one message, then with three.
    assert saved_before_asking == [0, 2]

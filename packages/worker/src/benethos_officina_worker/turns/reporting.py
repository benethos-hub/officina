"""Turn the steps of an agent into the events of the contract.

This module does not know where the events go. It hands them to a function
it is given.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Set
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

from pydantic import BaseModel
from pydantic_ai import DeferredToolRequests
from pydantic_ai.messages import (
    ModelResponse,
    ToolCallEvent,
    ToolCallPart,
    ToolResultEvent,
    ToolReturnPart,
)

from benethos_officina_common.messaging.event_data import (
    MAX_QUERIES,
    AgentWaitsData,
    CommandCheckedData,
    FoundPage,
    ModelRespondedData,
    PersonMessageData,
    ToolCalledData,
    ToolReturnedData,
    WaitingCall,
    WebSearchedData,
)
from benethos_officina_common.messaging.events import (
    Event,
    EventFrame,
    ToolCalled,
    ToolReturned,
)
from benethos_officina_common.messaging.tree import CallResult
from benethos_officina_common.messaging.turns import PersonMessage
from benethos_officina_common.texts import MAX_NAMES, cut_name, cut_names, cut_text
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.tools.calls import given_id
from benethos_officina_worker.web.search import Searched

Report = Callable[[Event], Awaitable[None]]


class Reporter:
    """Numbers the events of one turn and hands them on.

    ``last_seq`` is the number of the last event of the agent before.
    """

    def __init__(
        self, run_id: UUID, agent_id: UUID, turn: int, last_seq: int, report: Report
    ) -> None:
        self._run_id = run_id
        self._agent_id = agent_id
        self._turn = turn
        self._seq = last_seq
        self._report = report
        self._one_by_one = asyncio.Lock()

    @property
    def last_seq(self) -> int:
        """The number of the newest event, also when it is still on its way."""
        return self._seq

    async def add(self, kind: type[EventFrame], data: BaseModel) -> None:
        """Report an event. A tool can do so while the turn reports another one."""
        async with self._one_by_one:
            await self._add(kind, data)

    async def _add(self, kind: type[EventFrame], data: BaseModel) -> None:
        self._seq += 1
        fields: dict[str, Any] = {
            "id": uuid4(),
            "run_id": self._run_id,
            "agent_id": self._agent_id,
            "turn": self._turn,
            "seq": self._seq,
            "time": datetime.now(UTC),
            "data": data,
        }
        await self._report(cast(Event, kind(**fields)))


def responded(
    response: ModelResponse, window: int | None, compacts_at: int | None
) -> ModelRespondedData:
    """Describe an answer.

    ``window`` is what the context of the model holds, and ``compacts_at`` the size at
    which the history is compacted next.
    """
    tools, tools_cut = cut_names(call.tool_name for call in response.tool_calls)
    usage = response.usage
    return ModelRespondedData(
        text=cut_text(response.text or ""),
        tools=tools,
        tools_cut=tools_cut,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        thinking_tokens=usage.output_reasoning_tokens,
        context_window=window,
        compacts_at=compacts_at,
    )


async def report_tool(
    step: object,
    reporter: Reporter,
    given: Set[str] = frozenset(),
    decided_on: Set[str] = frozenset(),
) -> None:
    """Report a call or its result, unless an earlier turn did so.

    Of a call with a given result both are reported. Of a call on which a person
    decided only the call is.
    """
    if isinstance(step, ToolCallEvent):
        if step.part.tool_call_id not in given | decided_on:
            await reporter.add(ToolCalled, called(step.part))
    elif isinstance(step, ToolResultEvent) and step.part.tool_call_id not in given:
        await reporter.add(ToolReturned, returned(step.part))


def called(call: ToolCallPart) -> ToolCalledData:
    return ToolCalledData(
        call_id=given_id(call.tool_call_id),
        tool=cut_name(call.tool_name),
        arguments=cut_text(call.args_as_json_str()),
    )


def returned(answer: ToolReturnPart) -> ToolReturnedData:
    return ToolReturnedData(
        call_id=given_id(answer.tool_call_id),
        tool=cut_name(answer.tool_name),
        succeeded=answer.outcome == "success",
        result=cut_text(answer.model_response_str(wrap_if_error=False)),
    )


def returned_later(call: ToolCallPart, result: CallResult) -> ToolReturnedData:
    """Describe a result that came from another agent."""
    return ToolReturnedData(
        call_id=given_id(call.tool_call_id),
        tool=cut_name(call.tool_name),
        succeeded=result.outcome != "failed",
        result=cut_text(result.text),
    )


def checked(call_id: str, verdict: Verdict) -> CommandCheckedData:
    return CommandCheckedData(
        call_id=given_id(call_id),
        stage=verdict.stage,
        verdict=verdict.decision,
        reason=cut_text(verdict.reason),
        input_tokens=verdict.input_tokens,
        output_tokens=verdict.output_tokens,
    )


def searched(call_id: str, question: str, result: Searched) -> WebSearchedData:
    return WebSearchedData(
        call_id=given_id(call_id),
        question=cut_text(question),
        queries=tuple(cut_name(query) for query in result.queries[:MAX_QUERIES]),
        pages=tuple(
            FoundPage(title=cut_name(one.title), address=one.address)
            for one in result.found
        ),
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
    )


def decided(call: ToolCallPart, *, allowed: bool) -> CommandCheckedData:
    """Describe the verdict of a person."""
    return CommandCheckedData(
        call_id=given_id(call.tool_call_id),
        stage="person",
        verdict="allow" if allowed else "refuse",
        reason=cut_text(""),
        input_tokens=0,
        output_tokens=0,
    )


def written(message: PersonMessage) -> PersonMessageData:
    return PersonMessageData(id=message.id, text=cut_text(message.text))


def waits(requests: DeferredToolRequests) -> AgentWaitsData:
    waiting = [
        WaitingCall(
            call_id=given_id(one.tool_call_id),
            tool=cut_name(one.tool_name),
            waits_for="verdict" if one in requests.approvals else "result",
        )
        for one in [*requests.approvals, *requests.calls][:MAX_NAMES]
    ]
    return AgentWaitsData(calls=tuple(waiting))

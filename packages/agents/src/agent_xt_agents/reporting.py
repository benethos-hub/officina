"""Run an agent and turn its steps into the events of the contract.

Each event is reported before the next step starts. This module does not
know where the events go. It hands them to a function it is given.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

from pydantic import BaseModel
from pydantic_ai import Agent, AgentRun
from pydantic_ai.messages import (
    ModelResponse,
    ToolCallEvent,
    ToolCallPart,
    ToolResultEvent,
    ToolReturnPart,
)
from pydantic_graph import End

from agent_xt_common.events import (
    AgentFailed,
    AgentFailedData,
    AgentFinished,
    AgentFinishedData,
    AgentStarted,
    AgentStartedData,
    Event,
    EventFrame,
    ModelRequested,
    ModelRequestedData,
    ModelResponded,
    ModelRespondedData,
    ToolCalled,
    ToolCalledData,
    ToolReturned,
    ToolReturnedData,
)
from agent_xt_common.texts import cut_name, cut_names, cut_text

Report = Callable[[Event], Awaitable[None]]


class ReportFailedError(Exception):
    """An event could not be reported. Its text says why."""


class _Reporter:
    """Numbers the events of one agent and hands them on."""

    def __init__(self, run_id: UUID, report: Report) -> None:
        self._run_id = run_id
        self._agent_id = uuid4()
        self._seq = 0
        self._report = report

    async def add[Kind: EventFrame](self, kind: type[Kind], data: BaseModel) -> Kind:
        self._seq += 1
        fields: dict[str, Any] = {
            "id": uuid4(),
            "run_id": self._run_id,
            "agent_id": self._agent_id,
            # The command runs an agent from its start to its end.
            "turn": 1,
            "seq": self._seq,
            "time": datetime.now(UTC),
            "data": data,
        }
        event = kind(**fields)
        try:
            await self._report(cast(Event, event))
        except Exception as error:
            raise ReportFailedError(str(error)) from error
        return event


async def run_and_report(
    agent: Agent[Path, str],
    task: str,
    directory: Path,
    *,
    run_id: UUID,
    model: str,
    report: Report,
) -> AgentFinished | AgentFailed:
    """Run an agent on a task and return its last event.

    ``model`` is the logical name of its model. An agent that fails gives
    ``AgentFailed``. An event that cannot be reported stops the run with
    ``ReportFailedError``.
    """
    reporter = _Reporter(run_id, report)
    started = AgentStartedData(
        agent=cut_name(agent.name or "agent"),
        model=cut_name(model),
        task=cut_text(task),
    )
    await reporter.add(AgentStarted, started)
    try:
        async with agent.iter(task, deps=directory) as run:
            finished = await _follow(run, reporter)
    except ReportFailedError:
        raise
    except Exception as error:
        failed = AgentFailedData(
            error=cut_name(type(error).__name__), message=cut_text(str(error))
        )
        return await reporter.add(AgentFailed, failed)
    return await reporter.add(AgentFinished, finished)


async def _follow(run: AgentRun[Path, str], reporter: _Reporter) -> AgentFinishedData:
    """Take the run from step to step and report each of them."""
    requests = 0
    node = run.next_node
    while not isinstance(node, End):
        if Agent.is_model_request_node(node):
            requests += 1
            await reporter.add(ModelRequested, ModelRequestedData(request=requests))
            node = await run.next(node)
            if Agent.is_call_tools_node(node):
                await reporter.add(ModelResponded, _responded(node.model_response))
        elif Agent.is_call_tools_node(node):
            async with node.stream(run.ctx) as steps:
                async for step in steps:
                    # A tool starts when the next step is asked for.
                    if isinstance(step, ToolCallEvent):
                        await reporter.add(ToolCalled, _called(step.part))
                    elif isinstance(step, ToolResultEvent):
                        await reporter.add(ToolReturned, _returned(step.part))
            node = await run.next(node)
        else:
            node = await run.next(node)
    return AgentFinishedData(
        result=cut_text(node.data.output),
        requests=run.usage.requests,
        input_tokens=run.usage.input_tokens,
        output_tokens=run.usage.output_tokens,
    )


def _responded(response: ModelResponse) -> ModelRespondedData:
    tools, tools_cut = cut_names(call.tool_name for call in response.tool_calls)
    return ModelRespondedData(
        text=cut_text(response.text or ""),
        tools=tools,
        tools_cut=tools_cut,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


def _called(call: ToolCallPart) -> ToolCalledData:
    return ToolCalledData(
        call_id=_call_id(call.tool_call_id),
        tool=cut_name(call.tool_name),
        arguments=cut_text(call.args_as_json_str()),
    )


def _returned(answer: ToolReturnPart) -> ToolReturnedData:
    return ToolReturnedData(
        call_id=_call_id(answer.tool_call_id),
        tool=cut_name(answer.tool_name),
        succeeded=answer.outcome == "success",
        result=cut_text(answer.model_response_str(wrap_if_error=False)),
    )


def _call_id(given: str) -> str:
    """Bring the id of a call into the form of the contract.

    The model chooses it. The call and its result go the same way, so both
    carry the same id.
    """
    return cut_name(given.strip()) or "none"

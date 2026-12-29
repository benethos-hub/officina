"""Work through one turn of an agent.

Each message between the agent and its model is a step. A step is stored and
its event reported before the next one starts. So another worker can go on
after the last stored step.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    ToolCallEvent,
    ToolResultEvent,
)
from pydantic_graph import End

from agent_xt_agents.connection import ServerConnectionError, TurnOverError
from agent_xt_agents.reporting import Reporter, called, responded, returned
from agent_xt_common.events import (
    AgentFailed,
    AgentFailedData,
    AgentFinished,
    AgentFinishedData,
    AgentStarted,
    AgentStartedData,
    AgentWentOn,
    AgentWentOnData,
    ModelRequested,
    ModelRequestedData,
    ModelResponded,
    ToolCalled,
    ToolReturned,
)
from agent_xt_common.texts import cut_name, cut_text
from agent_xt_common.turns import MAX_STEP, Briefing, Step

StoreStep = Callable[[Step], Awaitable[None]]
BuildAgent = Callable[[Briefing], Agent[Path, str]]


class StepTooLargeError(Exception):
    """A message is larger than the server stores."""


class Conversation:
    """The messages between an agent and its model, each stored as a step."""

    def __init__(self, stored: list[Step], store: StoreStep) -> None:
        self.messages: list[ModelMessage] = []
        for step in stored:
            self.messages += ModelMessagesTypeAdapter.validate_json(step.message)
        self._store = store

    async def add(self, message: ModelMessage) -> None:
        """Store a message. It is part of the conversation from then on."""
        data = ModelMessagesTypeAdapter.dump_json([message])
        if len(data) > MAX_STEP:
            raise StepTooLargeError(
                f"A message has {len(data)} bytes. The server stores {MAX_STEP}."
            )
        # The run of the library can join two messages to one. The steps are
        # counted here and not there.
        await self._store(Step(number=len(self.messages) + 1, message=data))
        self.messages.append(message)

    @property
    def responses(self) -> list[ModelResponse]:
        return [one for one in self.messages if isinstance(one, ModelResponse)]

    @property
    def result(self) -> str | None:
        """The text of the last answer, when the agent has finished with it."""
        last = self.messages[-1] if self.messages else None
        if isinstance(last, ModelResponse) and not last.tool_calls:
            return last.text or None
        return None


async def work_turn(
    build: BuildAgent,
    briefing: Briefing,
    conversation: Conversation,
    directory: Path,
    reporter: Reporter,
) -> None:
    """Let an agent go on from its last stored step until its turn ends.

    An agent that fails ends its turn too. ``ServerConnectionError`` and
    ``TurnOverError`` mean that the turn did not end here.
    """
    await _report_begin(briefing, reporter)
    try:
        # A worker can be lost between the last answer and the last event.
        # The model is then not asked again.
        result = conversation.result
        if result is None:
            agent = build(briefing)
            result = await _run(agent, briefing.task, conversation, directory, reporter)
    except (ServerConnectionError, TurnOverError):
        raise
    except Exception as error:
        failed = AgentFailedData(
            error=cut_name(type(error).__name__), message=cut_text(str(error))
        )
        await reporter.add(AgentFailed, failed)
        return
    responses = conversation.responses
    finished = AgentFinishedData(
        result=cut_text(result),
        requests=len(responses),
        input_tokens=sum(one.usage.input_tokens for one in responses),
        output_tokens=sum(one.usage.output_tokens for one in responses),
    )
    await reporter.add(AgentFinished, finished)


async def _report_begin(briefing: Briefing, reporter: Reporter) -> None:
    if briefing.went_on is not None:
        await reporter.add(AgentWentOn, AgentWentOnData(reason=briefing.went_on))
        return
    started = AgentStartedData(
        agent=briefing.type.name,
        model=briefing.type.model,
        task=cut_text(briefing.task),
    )
    await reporter.add(AgentStarted, started)


async def _run(
    agent: Agent[Path, str],
    task: str,
    conversation: Conversation,
    directory: Path,
    reporter: Reporter,
) -> str:
    before = list(conversation.messages)
    # The run then begins with this request, which is stored already.
    request_is_stored = bool(before) and isinstance(before[-1], ModelRequest)
    async with agent.iter(
        None if before else task, message_history=before or None, deps=directory
    ) as run:
        node = run.next_node
        while not isinstance(node, End):
            if Agent.is_model_request_node(node):
                if not request_is_stored:
                    await conversation.add(node.request)
                request_is_stored = False
                number = len(conversation.responses) + 1
                await reporter.add(ModelRequested, ModelRequestedData(request=number))
                node = await run.next(node)
                if Agent.is_call_tools_node(node):
                    await conversation.add(node.model_response)
                    await reporter.add(ModelResponded, responded(node.model_response))
            elif Agent.is_call_tools_node(node):
                async with node.stream(run.ctx) as steps:
                    async for step in steps:
                        # A tool starts when the next step is asked for.
                        if isinstance(step, ToolCallEvent):
                            await reporter.add(ToolCalled, called(step.part))
                        elif isinstance(step, ToolResultEvent):
                            await reporter.add(ToolReturned, returned(step.part))
                node = await run.next(node)
            else:
                node = await run.next(node)
    return node.data.output

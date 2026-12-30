"""The requests of one compaction: what an agent is asked beside its work."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final
from uuid import UUID

from pydantic_ai import Agent
from pydantic_ai.exceptions import OutputTokenLimitExceeded
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolReturnPart,
)
from pydantic_graph import End

from benethos_officina_common.descriptions.agent_types import MEMORY_TOOLS
from benethos_officina_common.messaging.events import (
    CompactionPurpose,
    ModelRequested,
    ModelRequestedData,
    ModelResponded,
    ToolCalled,
    ToolReturned,
)
from benethos_officina_worker.agent import RunnableAgent
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.turns.conversation import Conversation
from benethos_officina_worker.turns.reporting import (
    Reporter,
    called,
    report_tool,
    responded,
    returned,
)
from benethos_officina_worker.turns.wording import NOT_NOW

# The most requests of one compaction.
MOST_REQUESTS: Final = 6


class RequestsOfCompaction:
    """Asks an agent behind its whole history, with the same instructions and tools.

    So the cache of the provider holds. Only the tools of the memory do something. Each
    message is stored beside the history, which is ``messages`` here. ``meets`` is the
    wish of a person.
    """

    def __init__(
        self,
        agent: RunnableAgent,
        conversation: Conversation,
        around: Surroundings,
        reporter: Reporter,
        messages: Sequence[ModelMessage],
        *,
        meets: UUID | None,
        window: int | None,
        compacts_at: int | None,
    ) -> None:
        self._agent = agent
        self._conversation = conversation
        self._around = around
        self._reporter = reporter
        self._meets = meets
        self._window = window
        self._compacts_at = compacts_at
        self._messages: list[ModelMessage] = list(messages)
        self.answers: list[ModelResponse] = []

    @property
    def left(self) -> int:
        """How many requests there still can be."""
        return MOST_REQUESTS - len(self.answers)

    async def ask(
        self, note: ModelRequest, purpose: CompactionPurpose, most: int = MOST_REQUESTS
    ) -> str | None:
        """Ask for something and return the words of the agent.

        Return ``None`` when it calls tools until no request is left.
        """
        until = max(self.left - most, 0)
        await self._keep(note)
        while self.left > until:
            answer = await self._go_on(purpose, until)
            if answer is not None:
                return answer.text or ""
        return None

    async def _go_on(
        self, purpose: CompactionPurpose, until: int
    ) -> ModelResponse | None:
        """Let the agent use the memory until it answers in words.

        Return ``None`` when it does something else or when no request is left.
        """
        async with self._agent.iter(
            None,
            message_history=list(self._messages),
            deps=self._around,
            output_type=self._ends(),
        ) as run:
            node = run.next_node
            while not isinstance(node, End):
                if Agent.is_model_request_node(node):
                    if self.left <= until:
                        return None
                    await self._report_request(purpose)
                    node = await run.next(node)
                    if not Agent.is_call_tools_node(node):
                        continue
                    answer = node.model_response
                    await self._take(answer)
                    if not answer.tool_calls:
                        return answer
                    if any(
                        one.tool_name not in MEMORY_TOOLS for one in answer.tool_calls
                    ):
                        await self._refuse(answer)
                        return None
                elif Agent.is_call_tools_node(node):
                    async with node.stream(run.ctx) as steps:
                        async for step in steps:
                            await report_tool(step, self._reporter)
                    node = await run.next(node)
                    if Agent.is_model_request_node(node):
                        await self._keep(node.request)
                else:
                    node = await run.next(node)
        return None

    def _ends(self) -> Any:
        """Return how the agent can end, and by words in any case.

        A model that has to call a tool could not write a summary.
        """
        ends = self._agent.output_type
        ends = ends if isinstance(ends, list) else [ends]
        return ends if str in ends else [*ends, str]

    async def _report_request(self, purpose: CompactionPurpose) -> None:
        number = self._conversation.requests + 1
        asked = ModelRequestedData(request=number, purpose=purpose)
        await self._reporter.add(ModelRequested, asked)

    async def _take(self, answer: ModelResponse) -> None:
        await self._keep(answer)
        self.answers.append(answer)
        # What it asks of the memory belongs to this answer.
        self._around.tree.step = self._conversation.last_step
        said = responded(answer, self._window, self._compacts_at)
        await self._reporter.add(ModelResponded, said)
        if answer.finish_reason == "length":
            raise OutputTokenLimitExceeded("The answer was cut off.")

    async def _refuse(self, answer: ModelResponse) -> None:
        """Say of every call of an answer that it comes after the summary."""
        parts = [
            ToolReturnPart(one.tool_name, NOT_NOW, one.tool_call_id, outcome="failed")
            for one in answer.tool_calls
        ]
        for call, part in zip(answer.tool_calls, parts, strict=True):
            await self._reporter.add(ToolCalled, called(call))
            await self._reporter.add(ToolReturned, returned(part))
        await self._keep(ModelRequest(parts=list(parts)))

    async def _keep(self, message: ModelMessage) -> None:
        await self._conversation.add_beside(message, self._meets)
        self._messages.append(message)

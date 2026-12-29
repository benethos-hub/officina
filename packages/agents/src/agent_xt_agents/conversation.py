"""The messages between an agent and its model, each stored as a step."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)

from agent_xt_common.turns import MAX_STEP, Step

StoreStep = Callable[[Step], Awaitable[None]]


class StepTooLargeError(Exception):
    """A message is larger than the server stores."""


class Conversation:
    """Begins with the stored steps. A message that is added is stored first."""

    def __init__(self, stored: list[Step], store: StoreStep) -> None:
        self.messages: list[ModelMessage] = []
        for step in stored:
            self.messages += ModelMessagesTypeAdapter.validate_json(step.message)
        self._store = store

    async def add(self, message: ModelMessage) -> None:
        data = ModelMessagesTypeAdapter.dump_json([message])
        if len(data) > MAX_STEP:
            raise StepTooLargeError(
                f"A message has {len(data)} bytes. The server stores {MAX_STEP}."
            )
        # The run of the library can join two messages to one. The steps are
        # counted here and not there.
        await self._store(Step(number=len(self.messages) + 1, message=data))
        self.messages.append(message)

    async def add_request(self, request: ModelRequest) -> None:
        """Store what a request holds beside the stored ones before it.

        A run that goes on begins with a request that is stored already. The
        library also joins requests that follow each other.
        """
        stored = self._requests_at_the_end()
        known = [part for one in stored for part in one.parts]
        new = [part for part in request.parts if part not in known]
        if new or not stored:
            await self.add(replace(request, parts=new))

    @property
    def responses(self) -> list[ModelResponse]:
        return [one for one in self.messages if isinstance(one, ModelResponse)]

    @property
    def last_response(self) -> int:
        """The number of the step with the last answer of the model, or 0."""
        return len(self.messages) - len(self._requests_at_the_end())

    @property
    def open_calls(self) -> list[ToolCallPart]:
        """The calls of the last answer that have no stored result."""
        if not self.responses:
            return []
        returned = {
            part.tool_call_id
            for request in self._requests_at_the_end()
            for part in request.parts
            if isinstance(part, ToolReturnPart)
        }
        calls = self.responses[-1].tool_calls
        return [one for one in calls if one.tool_call_id not in returned]

    @property
    def waits(self) -> bool:
        """Whether every call that is still open waits for another agent.

        The other results of an answer are stored together, before the agent
        waits. So a call that is open after them is one that waits.
        """
        return bool(self._requests_at_the_end() and self.open_calls)

    @property
    def result(self) -> str | None:
        """The text of the last answer, when the agent has finished with it."""
        last = self.messages[-1] if self.messages else None
        if isinstance(last, ModelResponse) and not last.tool_calls:
            return last.text or None
        return None

    def _requests_at_the_end(self) -> list[ModelRequest]:
        requests: list[ModelRequest] = []
        for message in reversed(self.messages):
            if not isinstance(message, ModelRequest):
                break
            requests.insert(0, message)
        return requests

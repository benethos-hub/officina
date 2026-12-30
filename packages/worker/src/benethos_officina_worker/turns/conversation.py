"""The messages between an agent and its model, each stored as a step."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from benethos_officina_common.messaging.turns import MAX_STEP, PersonMessage, Step
from benethos_officina_worker.turns.known import Known, was_reminded
from benethos_officina_worker.turns.marks import Mark
from benethos_officina_worker.turns.pictures import without_pictures

_log = logging.getLogger(__name__)

type Messages = tuple[PersonMessage, ...]
# Stores a step that holds these messages of persons. Returns those that wait.
StoreStep = Callable[[Step, Messages], Awaitable[Messages]]


class StepTooLargeError(Exception):
    """A message is larger than the server stores."""


class Conversation:
    """Begins with the stored steps. A message that is added is stored first.

    The steps begin with the newest mark when there is one. A message of a compaction is
    no part of the history. ``waiting`` is what persons wrote to the agent and no stored
    step holds.
    """

    def __init__(
        self, stored: list[Step], store: StoreStep, waiting: Messages = ()
    ) -> None:
        self.messages: list[ModelMessage] = []
        # The number of the step of each message, and of the last step of all.
        self._numbers: list[int] = []
        self._last_step = 0
        # What was known at the mark, and the answers of compactions since then.
        self._at_mark = Known()
        self._beside: list[ModelResponse] = []
        for step in stored:
            self._take(step)
        self._store = store
        self._waiting = waiting

    async def add(self, message: ModelMessage, takes: Messages = ()) -> None:
        data = ModelMessagesTypeAdapter.dump_json([without_pictures(message)])
        if len(data) > MAX_STEP and isinstance(message, ModelResponse):
            # The thinking helps with the next request, and it works without it.
            _log.warning("An answer of %s bytes is stored without thinking.", len(data))
            message = _without_thinking(message)
            data = ModelMessagesTypeAdapter.dump_json([message])
        if len(data) > MAX_STEP:
            raise StepTooLargeError(
                f"A message has {len(data)} bytes. The server stores {MAX_STEP}."
            )
        # The run of the library can join two messages to one. The steps are
        # counted here and not there.
        step = Step(number=self._last_step + 1, message=data)
        self._waiting = await self._store(step, takes)
        self._last_step = step.number
        self.messages.append(message)
        self._numbers.append(step.number)

    def _take(self, step: Step) -> None:
        """Take a stored step into the history."""
        self._last_step = step.number
        if step.sort == "mark":
            mark = Mark.model_validate_json(step.message)
            self.messages, self._numbers = [mark.message], [step.number]
            self._at_mark, self._beside = mark.known, []
            return
        messages = ModelMessagesTypeAdapter.validate_json(step.message)
        if step.sort == "compaction":
            self._beside += [one for one in messages if isinstance(one, ModelResponse)]
            return
        self.messages += messages
        self._numbers += [step.number] * len(messages)

    async def add_request(self, request: ModelRequest, takes: Messages = ()) -> None:
        """Store what a request holds beside the stored ones before it.

        A run that goes on begins with a request that is stored already. The
        library also joins requests that follow each other.
        """
        stored = self._requests_at_the_end()
        known = [part for one in stored for part in one.parts]
        new = [part for part in request.parts if part not in known]
        if new or not stored:
            await self.add(replace(request, parts=new), takes)

    async def add_next_request(
        self, request: ModelRequest
    ) -> tuple[ModelRequest, Messages]:
        """Store a request that goes to the model now, with what persons wrote.

        Return the request with their messages and those that it took. More can
        arrive while it is stored. It takes them too.
        """
        taken: Messages = ()
        while True:
            takes = self._waiting
            parts = [one for one in _prompts(takes) if one not in request.parts]
            request = replace(request, parts=[*request.parts, *parts])
            await self.add_request(request, takes)
            taken += takes
            # The same ones again would mean that no step was stored.
            if self._waiting in ((), takes):
                return request, taken

    @property
    def prompts(self) -> list[UserPromptPart]:
        """What persons wrote and no request holds yet, as parts of a request."""
        return _prompts(self._waiting)

    @property
    def responses(self) -> list[ModelResponse]:
        """The answers since the newest mark."""
        return [one for one in self.messages if isinstance(one, ModelResponse)]

    @property
    def last_response(self) -> int:
        """The number of the step with the last answer of the model, or 0."""
        before = len(self.messages) - len(self._requests_at_the_end())
        return self._numbers[before - 1] if before else 0

    @property
    def known(self) -> Known:
        """What code finds in the whole history, also before the newest mark."""
        return self._at_mark.after(self.messages, self._beside)

    @property
    def requests(self) -> int:
        """How many requests to the model were answered, those of compactions too."""
        return self._at_mark.requests + len(self.responses) + len(self._beside)

    @property
    def was_reminded(self) -> bool:
        return self._at_mark.reminded or was_reminded(self.messages)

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
    def has_answered(self) -> bool:
        """Whether the last message is an answer that calls no tool."""
        last = self.messages[-1] if self.messages else None
        return isinstance(last, ModelResponse) and not last.tool_calls

    @property
    def result(self) -> str | None:
        """The text of the last answer, when the agent has finished with it.

        It goes on when a person wrote something meanwhile.
        """
        if self._waiting or not self.has_answered:
            return None
        return self.responses[-1].text or None

    def _requests_at_the_end(self) -> list[ModelRequest]:
        requests: list[ModelRequest] = []
        for message in reversed(self.messages):
            if not isinstance(message, ModelRequest):
                break
            requests.insert(0, message)
        return requests


def _without_thinking(response: ModelResponse) -> ModelResponse:
    parts = [one for one in response.parts if not isinstance(one, ThinkingPart)]
    return replace(response, parts=parts)


def _prompts(messages: Messages) -> list[UserPromptPart]:
    # The time tells two messages with the same text apart.
    return [UserPromptPart(one.text, timestamp=one.time) for one in messages]

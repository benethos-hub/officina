"""The messages between an agent and its model, each stored as a step."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from typing import TypeAlias, TypeVar
from uuid import UUID

from pydantic_ai.messages import (
    InstructionBaselinePart,
    InstructionDeltaPart,
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from benethos_officina_common.messaging.turns import (
    MAX_STEP,
    CompactionWish,
    PersonMessage,
    Step,
    StepSort,
    StepStored,
)
from benethos_officina_worker.turns.known import Known, was_reminded
from benethos_officina_worker.turns.marks import Mark
from benethos_officina_worker.turns.pictures import without_pictures
from benethos_officina_worker.turns.size import next_size, size_of

Message = TypeVar("Message", bound=ModelMessage)

_log = logging.getLogger(__name__)

Messages: TypeAlias = tuple[PersonMessage, ...]
# Stores a step that holds these messages of persons, or that begins to meet the wish
# with this id. Returns what waits.
StoreStep = Callable[[Step, Messages, UUID | None], Awaitable[StepStored]]


class StepTooLargeError(Exception):
    """A message is larger than the server stores."""


class Conversation:
    """Begins with the stored steps. A message that is added is stored first.

    The steps begin with the newest mark when there is one. A message of a compaction is
    no part of the history. ``waiting`` is what persons wrote to the agent and no stored
    step holds, and ``wish`` what a person asked for that was not met yet.
    """

    def __init__(
        self,
        stored: list[Step],
        store: StoreStep,
        waiting: Messages = (),
        wish: CompactionWish | None = None,
    ) -> None:
        self.messages: list[ModelMessage] = []
        # The number of the step of each message, and of the last step of all.
        self._numbers: list[int] = []
        self._last_step = 0
        # What was known at the mark, and the answers of compactions since then.
        self._at_mark = Known()
        self._beside: list[ModelResponse] = []
        # What the last wish that was met asked every summary to keep.
        self.keep: str | None = None
        # Whether a compaction ended without a mark, and at which size one did.
        self._is_tried = False
        self._tried_at: int | None = None
        for step in stored:
            self._take(step)
        self._store = store
        self._waiting = waiting
        self.wish = wish

    async def add(self, message: ModelMessage, takes: Messages = ()) -> None:
        message, data = _to_store(message)
        await self._add_step("message", data, takes)
        self._goes_on()
        self.messages.append(message)
        self._numbers.append(self._last_step)

    async def add_answer(
        self, answer: ModelResponse, told: Sequence[ModelRequestPart] = ()
    ) -> None:
        """Store an answer, and with it which instructions its request was sent with.

        The library notes that in the request when it sends it, so it is not stored yet.
        """
        known = [part for one in self._requests_at_the_end() for part in one.parts]
        new = [part for part in told if part not in known]
        before = [ModelRequest(parts=new)] if new else []
        answer, data = _to_store(answer, before)
        await self._add_step("message", data)
        self._goes_on()
        self.messages += [*before, answer]
        self._numbers += [self._last_step] * (len(before) + 1)

    async def add_beside(self, message: ModelMessage, meets: UUID | None) -> None:
        """Store a message of a compaction. The history stays as it is."""
        message, data = _to_store(message)
        await self._add_step("compaction", data, meets=meets)
        self._is_tried = True
        if isinstance(message, ModelResponse):
            self._beside.append(message)

    async def begin_anew(self, mark: Mark) -> None:
        """Store a mark. The history begins with it from now on."""
        data = mark.model_dump_json().encode()
        _refuse_large(data)
        await self._add_step("mark", data)
        self._begin_with(mark)

    async def _add_step(
        self,
        sort: StepSort,
        data: bytes,
        takes: Messages = (),
        meets: UUID | None = None,
    ) -> None:
        # The run of the library can join two messages to one. The steps are
        # counted here and not there.
        step = Step(number=self._last_step + 1, sort=sort, message=data)
        stored = await self._store(step, takes, meets)
        self._waiting, self.wish = stored.messages, stored.wish
        self._last_step = step.number

    def _take(self, step: Step) -> None:
        """Take a stored step into the history."""
        self._last_step = step.number
        if step.sort == "mark":
            self._begin_with(Mark.model_validate_json(step.message))
            return
        messages = ModelMessagesTypeAdapter.validate_json(step.message)
        if step.sort == "compaction":
            self._beside += [one for one in messages if isinstance(one, ModelResponse)]
            self._is_tried = True
            return
        self._goes_on()
        self.messages += messages
        self._numbers += [step.number] * len(messages)

    def _begin_with(self, mark: Mark) -> None:
        """Take a mark into the place of the history. It is the newest step."""
        self.messages, self._numbers = [mark.message], [self._last_step]
        self._at_mark, self._beside = mark.known, []
        self.keep = mark.keep
        self._is_tried, self._tried_at = False, None

    def _goes_on(self) -> None:
        """Note that a compaction left no mark, now that the history goes on.

        One whose worker was lost is not told from one that failed before then.
        """
        if self._is_tried:
            self._is_tried, self._tried_at = False, size_of(self.messages)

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
    def last_step(self) -> int:
        """The number of the last stored step of any sort, or 0."""
        return self._last_step

    @property
    def size(self) -> int:
        """About how many tokens the next request has."""
        return size_of(self.messages)

    def next_size(self, limit: int, tried_at: int | None = None) -> int:
        """Return the size at which the history is compacted next.

        ``tried_at`` is the size at which that just failed.
        """
        begins_with = None
        if self._at_mark.requests and self.responses:
            begins_with = self.responses[0].usage.input_tokens
        return next_size(limit, begins_with, tried_at or self._tried_at)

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
    def last_answer(self) -> ModelResponse | None:
        """The last message, when it is an answer and nothing came after it."""
        last = self.messages[-1] if self.messages else None
        return last if isinstance(last, ModelResponse) else None

    @property
    def has_answered(self) -> bool:
        """Whether the last message is an answer that calls no tool."""
        return self.last_answer is not None and not self.last_answer.tool_calls

    @property
    def result(self) -> str | None:
        """The text of the last answer, when the agent has finished with it.

        It goes on when a person wrote something meanwhile.
        """
        if self._waiting or not self.has_answered:
            return None
        return self.responses[-1].text or None

    def leave_messages(self) -> None:
        """Let the messages that wait be. The server says that they came too late."""
        self._waiting = ()

    def _requests_at_the_end(self) -> list[ModelRequest]:
        requests: list[ModelRequest] = []
        for message in reversed(self.messages):
            if not isinstance(message, ModelRequest):
                break
            requests.insert(0, message)
        return requests


def instructions_noted_in(messages: Sequence[ModelMessage]) -> list[ModelRequestPart]:
    """Return what the newest request of a history notes on its instructions."""
    for message in reversed(messages):
        if isinstance(message, ModelRequest):
            kinds = InstructionBaselinePart | InstructionDeltaPart
            return [part for part in message.parts if isinstance(part, kinds)]
    return []


def _to_store(
    message: Message, before: Sequence[ModelRequest] = ()
) -> tuple[Message, bytes]:
    """Return a message as the history keeps it, and as a step does.

    ``before`` stands in the same step.
    """
    data = ModelMessagesTypeAdapter.dump_json([*before, without_pictures(message)])
    if len(data) > MAX_STEP and isinstance(message, ModelResponse):
        # The thinking helps with the next request, and it works without it.
        _log.warning("An answer of %s bytes is stored without thinking.", len(data))
        message = replace(
            message,
            parts=[one for one in message.parts if not isinstance(one, ThinkingPart)],
        )
        data = ModelMessagesTypeAdapter.dump_json([*before, message])
    _refuse_large(data)
    return message, data


def _refuse_large(data: bytes) -> None:
    if len(data) > MAX_STEP:
        raise StepTooLargeError(
            f"A message has {len(data)} bytes. The server stores {MAX_STEP}."
        )


def _prompts(messages: Messages) -> list[UserPromptPart]:
    # The time tells two messages with the same text apart.
    return [UserPromptPart(one.text, timestamp=one.time) for one in messages]

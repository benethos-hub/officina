"""Say how far the answer of the model of an agent is, while it arrives.

A sign holds a phase and two numbers. No text of the answer is in it.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Protocol, runtime_checkable
from uuid import UUID

from pydantic_ai.exceptions import ModelConnectionError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    ModelResponsePart,
    ModelResponseStreamEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ThinkingPartDelta,
    ToolCallPart,
    ToolCallPartDelta,
)
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings

from benethos_officina_common.messaging.signs import Phase, RequestSign

ShowSign = Callable[[RequestSign], Awaitable[None]]

# A usual estimate. It only has to say whether an answer grows.
_CHARACTERS_OF_A_TOKEN = 4


@runtime_checkable
class CountsThinking(Protocol):
    """A stream whose provider says how much a model thought and not what."""

    thinking_tokens: int


class Progress:
    """How far one answer is."""

    def __init__(self) -> None:
        self.phase: Phase = "waits"
        # Set when the phase is another one.
        self.changed = asyncio.Event()
        self._characters = 0
        self._stream: StreamedResponse | None = None

    @property
    def has_begun(self) -> bool:
        return self._stream is not None

    @property
    def tokens(self) -> int:
        """What has arrived, as an estimate."""
        stream = self._stream
        thought = stream.thinking_tokens if isinstance(stream, CountsThinking) else 0
        return thought + self._characters // _CHARACTERS_OF_A_TOKEN

    def begin(self, stream: StreamedResponse) -> None:
        self._stream = stream

    def take(self, event: ModelResponseStreamEvent) -> None:
        match event:
            case PartStartEvent(part=part):
                self._characters += _size_of(part)
                self._enter(_phase_of(part))
            case PartDeltaEvent(
                delta=TextPartDelta(content_delta=new)
                | ThinkingPartDelta(content_delta=new)
            ):
                self._characters += len(new or "")
            case PartDeltaEvent(delta=ToolCallPartDelta(args_delta=new)):
                # The arguments of a call come as text or as a whole.
                self._characters += len(str(new or ""))

    def _enter(self, phase: Phase | None) -> None:
        if phase is not None and phase != self.phase:
            self.phase = phase
            self.changed.set()


def _phase_of(part: ModelResponsePart) -> Phase | None:
    match part:
        case ThinkingPart():
            return "thinks"
        case TextPart():
            return "writes"
        case ToolCallPart():
            return "calls"
        case _:
            return None


def _size_of(part: ModelResponsePart) -> int:
    match part:
        case ThinkingPart(content=text) | TextPart(content=text):
            return len(text)
        case ToolCallPart(args=arguments):
            return len(str(arguments or ""))
        case _:
            return 0


class Signs:
    """Sends the signs of the requests of one turn.

    One is sent when the phase changes, and otherwise after ``interval`` seconds.
    """

    def __init__(
        self, run_id: UUID, agent_id: UUID, turn: int, show: ShowSign, interval: float
    ) -> None:
        self._run_id = run_id
        self._agent_id = agent_id
        self._turn = turn
        self._show = show
        self._interval = interval

    @asynccontextmanager
    async def of(self, progress: Progress) -> AsyncIterator[None]:
        """Send signs of a request until it is over, and one that says so."""
        begin = asyncio.get_running_loop().time()
        sending = asyncio.create_task(self._send_each(progress, begin))
        try:
            yield
        finally:
            sending.cancel()
            await asyncio.gather(sending, return_exceptions=True)
            await self._send(None, progress, begin)

    async def _send_each(self, progress: Progress, begin: float) -> None:
        while True:
            progress.changed.clear()
            await self._send(progress.phase, progress, begin)
            try:
                async with asyncio.timeout(self._interval):
                    await progress.changed.wait()
            except TimeoutError:
                pass

    async def _send(
        self, phase: Phase | None, progress: Progress, begin: float
    ) -> None:
        sign = RequestSign(
            run_id=self._run_id,
            agent_id=self._agent_id,
            turn=self._turn,
            phase=phase,
            seconds=int(asyncio.get_running_loop().time() - begin),
            tokens=progress.tokens,
        )
        await self._show(sign)


class Watched(WrapperModel):
    """A model whose answer is read while it arrives. The answer stays the same.

    A model that cannot send its answer in parts is asked as before, without signs. An
    answer that broke off counts as a lost connection.
    """

    def __init__(self, wrapped: Model, signs: Signs) -> None:
        super().__init__(wrapped)
        self._signs = signs

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        asked = messages, model_settings, model_request_parameters
        progress = Progress()
        try:
            async with (
                self._signs.of(progress),
                self.wrapped.request_stream(*asked) as stream,
            ):
                progress.begin(stream)
                async for event in stream:
                    progress.take(event)
                answer = stream.get()
                if answer.state == "incomplete":
                    raise ModelConnectionError(
                        self.model_name, "The answer of the model broke off."
                    )
                return answer
        except NotImplementedError:
            if progress.has_begun:
                raise
        return await self.wrapped.request(*asked)

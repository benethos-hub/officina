"""The signs that a worker sends while a model answers."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import pytest
from nats.aio.client import Client
from pydantic_ai.direct import model_request
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaThinkingCalls,
    DeltaThinkingPart,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)

from benethos_officina_common.messages import from_bytes
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.messaging.subjects import show_sign
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.turns.signs import Signs, Watched

ASKED: list[ModelMessage] = [ModelRequest.user_text_prompt("Look.")]
Part = str | DeltaThinkingCalls | DeltaToolCalls


class Shown(list[RequestSign]):
    """Keeps the signs that were sent."""

    async def add(self, sign: RequestSign) -> None:
        # What cannot be sent later is no sign.
        self.append(RequestSign.model_validate_json(sign.model_dump_json()))

    @property
    def phases(self) -> list[str | None]:
        return [one.phase for one in self]


def _watched(model: Model, shown: Shown, interval: float = 5) -> Watched:
    return Watched(model, Signs(uuid4(), uuid4(), 3, shown.add, interval))


async def _parts(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[Part]:
    """Think, write and call a tool, with time for a sign after each."""
    for one in ("private ", "thoughts" * 5):
        yield {0: DeltaThinkingPart(content=one)}
        await asyncio.sleep(0.01)
    for one in ("I ", "look."):
        yield one
        await asyncio.sleep(0.01)
    yield {2: DeltaToolCall("read_file", '{"path":')}
    await asyncio.sleep(0.01)
    yield {2: DeltaToolCall(json_args=' "notes.txt"}')}


async def test_each_new_phase_of_an_answer_gives_a_sign() -> None:
    shown = Shown()
    answer = await model_request(
        _watched(FunctionModel(stream_function=_parts), shown), ASKED
    )
    assert [type(part) for part in answer.parts] == [
        ThinkingPart,
        TextPart,
        ToolCallPart,
    ]
    assert answer.text == "I look."
    assert answer.tool_calls[0].args_as_dict() == {"path": "notes.txt"}
    assert shown.phases == ["waits", "thinks", "writes", "calls", None]
    tokens = [one.tokens for one in shown]
    assert (tokens[0], tokens) == (0, sorted(tokens))
    # 48 characters of thinking, 7 of text and 21 of the call.
    assert tokens[-1] == 19
    assert {one.turn for one in shown} == {3}


async def test_no_text_of_an_answer_is_in_a_sign() -> None:
    shown = Shown()
    await model_request(_watched(FunctionModel(stream_function=_parts), shown), ASKED)
    sent = "".join(one.model_dump_json() for one in shown)
    for text in ("private", "thoughts", "look", "read_file", "notes"):
        assert text not in sent


async def test_a_long_phase_gives_a_sign_now_and_then() -> None:
    async def slow(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        await asyncio.sleep(0.25)
        yield "Done."

    shown = Shown()
    model = _watched(FunctionModel(stream_function=slow), shown, interval=0.1)
    await model_request(model, ASKED)
    waits = shown.phases.count("waits")
    # At once and then twice. A slow machine can miss one.
    assert waits in {2, 3}
    assert shown.phases[waits:] in (["writes", None], [None])


async def test_a_model_that_sends_no_parts_is_asked_as_before() -> None:
    class InOnePart(FunctionModel):
        def request_stream(self, *_: Any, **__: Any) -> Any:
            raise NotImplementedError

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse([TextPart("Done.")])

    shown = Shown()
    answered = await model_request(_watched(InOnePart(answer), shown), ASKED)
    assert answered.text == "Done."
    # Nothing is said about how far it is.
    assert set(shown.phases) <= {None}


@pytest.mark.parametrize("error", [NotImplementedError, RuntimeError])
async def test_an_answer_that_breaks_off_fails_and_ends_its_signs(
    error: type[Exception],
) -> None:
    asked = 0

    async def broken(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str]:
        nonlocal asked
        asked += 1
        yield "I "
        raise error

    shown = Shown()
    with pytest.raises(error):
        await model_request(
            _watched(FunctionModel(stream_function=broken), shown), ASKED
        )
    assert (asked, shown.phases[-1]) == (1, None)


async def test_a_stop_ends_the_signs() -> None:
    async def endless(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str]:
        yield "I "
        await asyncio.sleep(600)

    shown = Shown()
    model = _watched(FunctionModel(stream_function=endless), shown)
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.1):
            await model_request(model, ASKED)
    assert shown.phases[-1] is None
    sent = len(shown)
    await asyncio.sleep(0.02)
    assert len(shown) == sent


async def test_a_worker_may_send_a_sign(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    signs = await server.subscribe(show_sign(subject_prefix))
    await server.flush()
    sign = RequestSign(
        run_id=uuid4(), agent_id=uuid4(), turn=1, phase="thinks", seconds=2, tokens=9
    )
    await worker.show_sign(sign)
    assert from_bytes(RequestSign, (await signs.next_msg(timeout=30)).data) == sign


async def test_a_sign_that_cannot_be_sent_stops_nobody(
    worker: WorkerConnection,
) -> None:
    await worker._client.close()
    await worker.show_sign(
        RequestSign(
            run_id=uuid4(), agent_id=uuid4(), turn=1, phase=None, seconds=0, tokens=0
        )
    )

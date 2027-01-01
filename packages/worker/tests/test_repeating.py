"""A model is asked again when its provider was away for a while."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.direct import model_request
from pydantic_ai.exceptions import (
    ModelConnectionError,
    ModelContextWindowExceededError,
    ModelEmptyResponseError,
    ModelHTTPError,
    ModelOverloadedError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelRequestRejectedError,
    ModelServerError,
)
from pydantic_ai.messages import ModelMessage, ModelRequest
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_worker.turns import repeating
from benethos_officina_worker.turns.repeating import Repeated
from benethos_officina_worker.turns.signs import Signs, Watched

ASKED: list[ModelMessage] = [ModelRequest.user_text_prompt("Look.")]


def _over_http(kind: Any, status: int, **more: Any) -> ModelHTTPError:
    return ModelHTTPError.for_category(
        kind, status_code=status, model_name="small", **more
    )


class Provider:
    """Raises these errors one after another, each in the middle of an answer."""

    def __init__(self, *errors: Exception) -> None:
        self._errors = list(errors)
        self.asked = 0

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str]:
        self.asked += 1
        yield "Half "
        if self._errors:
            raise self._errors.pop(0)
        yield "and whole."


async def _show(_: Any) -> None:
    return None


async def _answer(provider: Provider, within: float = 60, **more: Any) -> str | None:
    signs = Signs(uuid4(), uuid4(), 1, _show, 3)
    watched = Watched(FunctionModel(stream_function=provider), signs)
    more.setdefault("first_wait", 0)
    return (await model_request(Repeated(watched, within, **more), ASKED)).text


async def test_an_outage_that_passes_ends_nobody(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = Provider(
        _over_http(ModelOverloadedError, 529, body="private words"),
        _over_http(ModelRateLimitError, 429),
        _over_http(ModelServerError, 500),
        ModelConnectionError("small", "The connection was cut."),
        ModelEmptyResponseError("small", "private words"),
    )
    # What came before the errors is no part of it.
    assert await _answer(provider) == "Half and whole."
    assert provider.asked == 6
    assert [record.levelno for record in caplog.records] == [logging.WARNING] * 5
    assert "OverloadedError, status 529" in caplog.text
    assert "ModelConnectionError, status None" in caplog.text
    assert "private words" not in caplog.text


@pytest.mark.parametrize(
    "error",
    [
        _over_http(ModelQuotaExceededError, 429),
        _over_http(ModelRequestRejectedError, 400),
        _over_http(ModelContextWindowExceededError, 400),
        # The gateway says it with the status of a rate limit.
        _over_http(
            ModelRateLimitError, 429, body={"error": {"type": "budget_exceeded"}}
        ),
        # So long nobody waits.
        _over_http(ModelRateLimitError, 429, retry_after=3600),
        ValueError("something else"),
    ],
)
async def test_an_error_that_does_not_pass_is_raised_at_once(error: Exception) -> None:
    provider = Provider(error)
    with pytest.raises(type(error)):
        await _answer(provider)
    assert provider.asked == 1


async def test_the_last_error_is_raised_when_the_time_is_over() -> None:
    errors = [_over_http(ModelOverloadedError, 529) for _ in range(100)]
    provider = Provider(*errors)
    with pytest.raises(ModelOverloadedError):
        await _answer(provider, within=0.2, first_wait=0.05)
    # At once, after 0.05 and 0.15 seconds and at the end. A slow machine misses some.
    assert 2 <= provider.asked <= 4
    once = Provider(errors[0])
    with pytest.raises(ModelOverloadedError):
        await _answer(once, within=0)
    assert once.asked == 1
    # After a pause the server allows less than the worker does by itself.
    shorter = Provider(errors[0])
    with pytest.raises(ModelOverloadedError):
        await _answer(shorter, within=60, at_most=0)
    assert shorter.asked == 1


async def test_the_waits_grow_and_the_provider_can_name_a_longer_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waited: list[float] = []

    async def no_sleep(seconds: float) -> None:
        waited.append(seconds)

    monkeypatch.setattr(repeating.asyncio, "sleep", no_sleep)
    errors = [_over_http(ModelOverloadedError, 529) for _ in range(7)]
    errors[1] = _over_http(ModelRateLimitError, 429, retry_after=9)
    await _answer(Provider(*errors), within=600, first_wait=2)
    assert waited == [2, 9, 8, 16, 32, 60, 60]


async def test_an_answer_that_ended_without_its_end_is_asked_for_again() -> None:
    class EndsEarly(FunctionModel):
        """Its first stream ends as one whose last event never came."""

        streams = 0

        @asynccontextmanager
        async def request_stream(self, *asked: Any, **more: Any) -> AsyncIterator[Any]:
            self.streams += 1
            async with super().request_stream(*asked, **more) as stream:
                if self.streams == 1:
                    stream.state = "incomplete"
                yield stream

    model = EndsEarly(stream_function=Provider())
    watched = Watched(model, Signs(uuid4(), uuid4(), 1, _show, 3))
    with pytest.raises(ModelConnectionError, match="broke off"):
        await model_request(watched, ASKED)
    model.streams = 0
    answer = await model_request(Repeated(watched, 60, first_wait=0), ASKED)
    assert (answer.text, model.streams) == ("Half and whole.", 2)


async def test_a_stop_ends_the_wait() -> None:
    provider = Provider(_over_http(ModelOverloadedError, 529))
    asking = asyncio.create_task(_answer(provider, first_wait=50))
    while not provider.asked:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    asking.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asking
    assert provider.asked == 1

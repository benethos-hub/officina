"""The request to open a run and its answers, and their form as a message."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from agent_xt_common.events import ContractError
from agent_xt_common.texts import BoundedText


class _Message(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class OpenRun(_Message):
    """A worker asks the server to open a run for a task."""

    task: Annotated[BoundedText, Field(min_length=1)]


class RunOpened(_Message):
    """The server opened the run."""

    outcome: Literal["opened"] = "opened"
    run_id: UUID


class RunRefused(_Message):
    """The server did not open a run."""

    outcome: Literal["refused"] = "refused"
    reason: BoundedText


OpenRunAnswer = Annotated[RunOpened | RunRefused, Field(discriminator="outcome")]

_ANSWER: TypeAdapter[OpenRunAnswer] = TypeAdapter(OpenRunAnswer)


def request_to_bytes(request: OpenRun) -> bytes:
    """Return the request as the bytes of a message."""
    return request.model_dump_json().encode()


def request_from_bytes(message: bytes) -> OpenRun:
    """Return the request a message holds, or raise ``ContractError``."""
    try:
        return OpenRun.model_validate_json(message)
    except ValidationError:
        raise ContractError("the message is no request to open a run") from None


def answer_to_bytes(answer: OpenRunAnswer) -> bytes:
    """Return the answer as the bytes of a message."""
    return _ANSWER.dump_json(answer)


def answer_from_bytes(message: bytes) -> OpenRunAnswer:
    """Return the answer a message holds, or raise ``ContractError``."""
    try:
        return _ANSWER.validate_json(message)
    except ValidationError:
        raise ContractError("the message is no answer to the request") from None

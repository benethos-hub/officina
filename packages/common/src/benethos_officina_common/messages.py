"""The form of a message, and the error for one that does not have it."""

from __future__ import annotations

from typing import Literal, TypeVar

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from benethos_officina_common.texts import BoundedText

Kind = TypeVar("Kind", bound=BaseModel)
Answer = TypeVar("Answer")


class ContractError(ValueError):
    """A message does not have the form that the contract describes.

    The text of the error never holds content of the message.
    """


class Message(BaseModel):
    """A message between the server and a worker, but for the events."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        ser_json_bytes="base64",
        val_json_bytes="base64",
        hide_input_in_errors=True,
    )


class TurnOver(Message):
    """The turn is not the newest one or has ended. The worker lets go of it."""

    outcome: Literal["over"] = "over"


class Refused(Message):
    """The server could not do what a request asked."""

    outcome: Literal["refused"] = "refused"
    reason: BoundedText


def to_bytes(message: BaseModel) -> bytes:
    """Return a task, a request or an answer as the bytes of a message."""
    return message.model_dump_json().encode()


def from_bytes(kind: type[Kind], message: bytes) -> Kind:
    """Return the task or request a message holds, or raise ``ContractError``."""
    try:
        return kind.model_validate_json(message)
    except ValidationError:
        raise ContractError(f"the message is no {kind.__name__}") from None


def answer_from_bytes(form: TypeAdapter[Answer], message: bytes) -> Answer:
    """Return the answer a message holds, or raise ``ContractError``."""
    try:
        return form.validate_json(message)
    except ValidationError:
        raise ContractError("the message is no answer to the request") from None

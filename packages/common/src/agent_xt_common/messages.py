"""What the tasks, the requests and the answers have in common."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from agent_xt_common.events import ContractError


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


def to_bytes(message: BaseModel) -> bytes:
    """Return a task, a request or an answer as the bytes of a message."""
    return message.model_dump_json().encode()


def from_bytes[Kind: BaseModel](kind: type[Kind], message: bytes) -> Kind:
    """Return the task or request a message holds, or raise ``ContractError``."""
    try:
        return kind.model_validate_json(message)
    except ValidationError:
        raise ContractError(f"the message is no {kind.__name__}") from None


def answer_from_bytes[Answer](form: TypeAdapter[Answer], message: bytes) -> Answer:
    """Return the answer a message holds, or raise ``ContractError``."""
    try:
        return form.validate_json(message)
    except ValidationError:
        raise ContractError("the message is no answer to the request") from None

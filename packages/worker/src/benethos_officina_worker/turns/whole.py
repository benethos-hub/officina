"""Refuse an answer of a model that ended before its end."""

from __future__ import annotations

from pydantic_ai.exceptions import OutputTokenLimitExceeded, UnexpectedModelBehavior
from pydantic_ai.messages import ModelResponse


class AnswerStoppedError(UnexpectedModelBehavior):
    """The provider broke off an answer because of what stands in it."""


def refuse_cut(answer: ModelResponse) -> None:
    """Raise when an answer is not whole.

    The library would take the text for the whole result. It raises the first error by
    itself when a call of a tool is cut off.
    """
    if answer.finish_reason == "length":
        raise OutputTokenLimitExceeded("The answer was cut off.")
    if answer.finish_reason == "content_filter":
        raise AnswerStoppedError("The provider stopped the answer before its end.")

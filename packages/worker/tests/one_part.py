"""A model for the tests of the worker that sends each answer as a whole."""

from __future__ import annotations

from typing import Any

from pydantic_ai.models.function import FunctionModel


class InOnePart(FunctionModel):
    """Answers by a function, and refuses to send an answer in parts."""

    def request_stream(self, *_: Any, **__: Any) -> Any:
        raise NotImplementedError

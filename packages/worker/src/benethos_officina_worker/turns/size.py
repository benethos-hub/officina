"""How much of the context of a model a history takes, and when it is compacted."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from math import ceil
from typing import Final

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)

# For what no model counted yet. English text has more characters in a token, code and
# numbers can have fewer.
_CHARACTERS_OF_A_TOKEN: Final = 3
# The most fields that a picture has. One field is one token. The program that makes a
# picture ready holds the same number, but it can be imported in its container alone.
MOST_FIELDS: Final = 4_784
# A result with more tokens is left out when a request was too large.
_LARGE: Final = 1_000
_TOO_LARGE: Final = "[This result is too large. It is left out here.]"


def size_of(messages: Sequence[ModelMessage]) -> int:
    """Return about how many tokens the next request has.

    The model counted them up to its newest answer. What came since is estimated.
    """
    since: list[ModelRequest] = []
    for message in reversed(messages):
        if isinstance(message, ModelResponse):
            usage = message.usage
            counted = usage.input_tokens + usage.output_tokens
            return counted + sum(_estimated(one) for one in since)
        since.append(message)
    return sum(_estimated(one) for one in since)


def next_size(limit: int, begins_with: int | None, tried_at: int | None) -> int:
    """Return the size at which a history is compacted next.

    ``begins_with`` is its size right after the newest mark, and ``tried_at`` the one at
    which a compaction failed since then. An agent does not compact before every request
    when it has a large task or when its model writes no summary.
    """
    sizes = [limit]
    if begins_with is not None:
        sizes.append(begins_with + limit // 4)
    if tried_at is not None:
        sizes.append(tried_at + limit // 10)
    return max(sizes)


def without_newest_results(
    messages: Sequence[ModelMessage],
) -> tuple[list[ModelMessage], list[ToolCallPart]]:
    """Return a history without the large results behind the newest answer.

    With it come the calls that they belong to. Each keeps a result that says so, since
    a call without one is not valid. When none is large, all of them go.
    """
    count = 0
    while count < len(messages) and isinstance(messages[-1 - count], ModelRequest):
        count += 1
    if count == len(messages):
        return list(messages), []
    answer, newest = messages[-1 - count], messages[len(messages) - count :]
    results = {
        part.tool_call_id: _tokens_of(part)
        for message in newest
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }
    go = {one for one, size in results.items() if size > _LARGE} or set(results)
    calls = [
        one
        for one in answer.parts
        if isinstance(one, ToolCallPart) and one.tool_call_id in go
    ]
    changed = [
        replace(message, parts=[_left_out(part, go) for part in message.parts])
        for message in newest
        if isinstance(message, ModelRequest)
    ]
    return [*messages[: len(messages) - count], *changed], calls


def _left_out(part: ModelRequestPart, go: Collection[str]) -> ModelRequestPart:
    if isinstance(part, ToolReturnPart) and part.tool_call_id in go:
        name, call_id = part.tool_name, part.tool_call_id
        return ToolReturnPart(name, _TOO_LARGE, call_id, outcome=part.outcome)
    return part


def _estimated(request: ModelRequest) -> int:
    return sum(_tokens_of(part) for part in request.parts)


def _tokens_of(part: ModelRequestPart) -> int:
    if isinstance(part, ToolReturnPart):
        # A picture counts with its fields and not with the size of its data.
        shown, text = MOST_FIELDS * len(part.files), part.model_response_str()
    else:
        shown, text = 0, str(getattr(part, "content", ""))
    return shown + ceil(len(text) / _CHARACTERS_OF_A_TOKEN)

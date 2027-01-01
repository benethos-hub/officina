"""Which ways an agent has to end a turn."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from pydantic_ai import DeferredToolRequests, ToolOutput
from pydantic_ai.messages import ModelResponse
from pydantic_ai.output import OutputSpec

from benethos_officina_common.messaging.outcomes import Ends
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.tools.ending import (
    MAX_TRIES,
    Ended,
    end_check,
    end_directory,
    end_fold,
    end_joining,
    end_run,
)
from benethos_officina_worker.tools.requests_to_merge import end_request_to_merge

# An agent ends a turn with its result or with calls that wait.
Output = str | Ended | DeferredToolRequests

_ENDS: dict[Ends, Callable[..., Awaitable[Ended | str]]] = {
    "joining": end_joining,
    "check": end_check,
    "directory": end_directory,
    "request_to_merge": end_request_to_merge,
}


def ends_with_text(briefing: Briefing) -> bool:
    """Say whether a plain text is a result of the agent."""
    return str in ways_to_end(briefing)


def ends_with(answer: ModelResponse, briefing: Briefing) -> bool:
    """Say whether an answer of the model does nothing but end the run of the agent."""
    if not answer.tool_calls:
        return ends_with_text(briefing) and bool(answer.text)
    ends = {one.name for one in ways_to_end(briefing) if isinstance(one, ToolOutput)}
    return all(one.tool_name in ends for one in answer.tool_calls)


def ways_to_end(briefing: Briefing) -> list[OutputSpec[Output]]:
    """Return how a turn of the agent can end."""
    if briefing.ends is not None:
        name = f"end_{briefing.ends}"
        by_tool = ToolOutput[Output](
            _ENDS[briefing.ends], name=name, max_retries=MAX_TRIES
        )
        return [by_tool, DeferredToolRequests]
    of_console = briefing.console is not None and briefing.console.folds
    of_chat = briefing.talk is not None and briefing.talk.folds_to_size is not None
    if of_console or of_chat:
        fold = ToolOutput(end_fold, name="end_fold", max_retries=MAX_TRIES)
        return [fold, DeferredToolRequests]
    if briefing.console is None:
        return [str, DeferredToolRequests]
    # A model can still answer without it. The run then leaves no summary.
    ends = ToolOutput(end_run, name="end_run", max_retries=MAX_TRIES)
    return [ends, str, DeferredToolRequests]

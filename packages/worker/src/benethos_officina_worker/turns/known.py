"""What fixed code reads out of the history of an agent.

It looks there for files that the agent saved, for the versions that it knows and for
what it used. After a mark the messages before it are not read any more. So the mark
holds what was found in them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, Final

from pydantic import BaseModel, ConfigDict
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from benethos_officina_worker.tools.versions import versions_in

# What the system tells an agent before it ends begins with it.
NOTE: Final = "[A note of the system]"


class Known(BaseModel):
    """Everything that code needs from the messages of an agent that were left behind.

    It is a part of a stored mark. So a new field needs a default.
    """

    model_config = ConfigDict(frozen=True)

    # When the agent began, in seconds. Its copy was made before that.
    began: float = 0.0
    # What it saved as a result: the place that it named, if any, and the path.
    saved: tuple[tuple[str | None, str], ...] = ()
    # The names of the files that it fetched and of the skills that it loaded.
    fetched: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    # The newest version of each file of the project that it knows.
    versions: dict[str, int] = {}
    # Whether it was reminded of what would be lost.
    reminded: bool = False
    # Its answers, without those of a compaction.
    answers: int = 0
    # What it used, a compaction included.
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def after(
        self, messages: Sequence[ModelMessage], beside: Sequence[ModelResponse] = ()
    ) -> Known:
        """Return what is known after more messages.

        ``beside`` are the answers of compactions. They are in no history.
        """
        calls = list(_done(messages))
        answers = [one for one in messages if isinstance(one, ModelResponse)]
        used = [one.usage for one in (*answers, *beside)]
        return Known(
            began=self.began or _begun(messages),
            saved=_joined(
                self.saved,
                (
                    (given.get("place"), str(given["path"]))
                    for name, given in calls
                    if name == "save_result"
                ),
            ),
            fetched=_joined(self.fetched, _names(calls, "fetch_project_file")),
            skills=_joined(self.skills, _names(calls, "load_skill")),
            versions=self.versions | versions_in(messages),
            reminded=self.reminded or was_reminded(messages),
            answers=self.answers + len(answers),
            requests=self.requests + len(used),
            input_tokens=self.input_tokens + sum(one.input_tokens for one in used),
            output_tokens=self.output_tokens + sum(one.output_tokens for one in used),
        )


def reminder_in(message: ModelMessage) -> str | None:
    """Return the reminder that a request holds, or ``None``."""
    if not isinstance(message, ModelRequest):
        return None
    for part in message.parts:
        if isinstance(part, UserPromptPart) and str(part.content).startswith(NOTE):
            return str(part.content)
    return None


def was_reminded(messages: Iterable[ModelMessage]) -> bool:
    return any(reminder_in(one) is not None for one in messages)


def _joined[One](before: Iterable[One], new: Iterable[One]) -> tuple[One, ...]:
    """Return each one once, in its order."""
    return tuple(dict.fromkeys([*before, *new]))


def _names(calls: Iterable[tuple[str, dict[str, Any]]], tool: str) -> list[str]:
    return [str(given["name"]) for name, given in calls if name == tool]


def _done(messages: Iterable[ModelMessage]) -> Iterable[tuple[str, dict[str, Any]]]:
    """Return the calls that succeeded, each with the tool and its arguments."""
    messages = list(messages)
    succeeded = {
        part.tool_call_id
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.outcome == "success"
    }
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolCallPart) and part.tool_call_id in succeeded:
                yield part.tool_name, part.args_as_dict()


def _begun(messages: Iterable[ModelMessage]) -> float:
    for message in messages:
        for part in message.parts:
            if isinstance(part, UserPromptPart) and isinstance(
                part.timestamp, datetime
            ):
                return part.timestamp.timestamp()
    return 0.0

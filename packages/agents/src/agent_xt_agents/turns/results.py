"""Remind an agent of files that would not last."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Final

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolReturnPart,
    UserPromptPart,
)

from agent_xt_agents.shared.parts import TEMP, WORKING_COPY, PartGoneError, Parts
from agent_xt_common.messaging.turns import Briefing

_BEGIN: Final = "[A note of the system] You have not saved these files:"
_END: Final = (
    "They are removed when you end. Save what is a result of your task with"
    " save_result. Leave the rest. Then give your whole answer once more, since the"
    " last answer is the one that counts."
)
_MOST_NAMES: Final = 10
# What a program puts there is hardly a result.
_NO_RESULTS: Final = frozenset({"node_modules", "__pycache__", "venv"})
# A reminder must not bring an agent to its last request.
_ROOM_FOR_REQUESTS: Final = 5


def reminder(
    briefing: Briefing, works_in: Path | Parts | None, messages: list[ModelMessage]
) -> str | None:
    """Return what an agent is told once before it ends, or ``None``.

    It names files of the part for work in between when the agent saved nothing, and
    files that are too large for a commit. An agent in the workplace of another one is
    told nothing. That one is, when it ends.
    """
    kind = briefing.type
    if kind.workplace != "own" or "save_result" not in kind.tools:
        return None
    if not isinstance(works_in, Parts) or was_reminded(messages):
        return None
    answers = sum(isinstance(one, ModelResponse) for one in messages)
    if answers + _ROOM_FOR_REQUESTS > briefing.max_requests:
        return None
    saved, fetched = _calls(messages, works_in)
    found: list[str] = []
    if not saved:
        found += [
            f"{TEMP}: {path}"
            for path, _ in _files_below(works_in, TEMP)
            if path not in fetched
        ]
    if briefing.largest_file is not None and works_in.first == WORKING_COPY:
        begun = _begun(messages)
        found += [
            f"{WORKING_COPY}: {path}, too large for a commit"
            for path, state in _files_below(works_in, WORKING_COPY)
            if state.st_size > briefing.largest_file
            and max(state.st_mtime, state.st_ctime) > begun
            and (WORKING_COPY, path) not in saved
        ]
    if not found:
        return None
    lines = [f"- {one}" for one in sorted(found)[:_MOST_NAMES]]
    if (more := len(found) - _MOST_NAMES) > 0:
        lines.append(f"- {more} more")
    return "\n".join([_BEGIN, *lines, _END])


def reminder_in(message: ModelMessage) -> str | None:
    """Return the reminder that a request holds, or ``None``."""
    if not isinstance(message, ModelRequest):
        return None
    for part in message.parts:
        if isinstance(part, UserPromptPart) and str(part.content).startswith(_BEGIN):
            return str(part.content)
    return None


def was_reminded(messages: list[ModelMessage]) -> bool:
    return any(reminder_in(one) is not None for one in messages)


def _calls(
    messages: list[ModelMessage], works_in: Parts
) -> tuple[set[tuple[str, str]], set[str]]:
    """Return which files the agent saved, by part and path, and which it fetched."""
    succeeded = {
        part.tool_call_id
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.outcome == "success"
    }
    saved, fetched = set[tuple[str, str]](), set[str]()
    for message in messages:
        if not isinstance(message, ModelResponse):
            continue
        for call in message.tool_calls:
            if call.tool_call_id not in succeeded:
                continue
            given: dict[str, Any] = call.args_as_dict()
            if call.tool_name == "save_result":
                path = os.path.normpath(str(given["path"])).replace(os.sep, "/")
                saved.add((given.get("place") or works_in.first, path))
            elif call.tool_name == "fetch_project_file":
                fetched.add(str(given["name"]))
    return saved, fetched


def _files_below(works_in: Parts, place: str) -> Iterator[tuple[str, os.stat_result]]:
    """Return the files of a part with their paths. A link is not followed."""
    try:
        root = works_in.temp if place == TEMP else works_in.working_copy
    except PartGoneError:
        return
    for folder, folders, names in os.walk(root):
        folders[:] = [one for one in folders if not _is_left_out(one)]
        for name in names:
            path = Path(folder) / name
            if _is_left_out(name) or path.is_symlink():
                continue
            try:
                state = path.stat()
            except OSError:
                continue
            yield str(PurePosixPath(path.relative_to(root).as_posix())), state


def _is_left_out(name: str) -> bool:
    return name.startswith(".") or name in _NO_RESULTS


def _begun(messages: list[ModelMessage]) -> float:
    """Return when the agent began. Its copy was made before that."""
    for message in messages:
        for part in message.parts:
            if isinstance(part, UserPromptPart) and isinstance(
                part.timestamp, datetime
            ):
                return part.timestamp.timestamp()
    return 0.0

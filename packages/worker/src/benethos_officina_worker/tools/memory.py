"""The tools for the memory: keep a point, look for one and read it.

The server keeps the points. It decides what an agent may do with one.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from copy import deepcopy
from dataclasses import replace
from typing import Literal

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.tools import ToolDefinition, ToolPrepareFunc

from benethos_officina_common.messaging.memory import (
    MAX_EVIDENCE,
    MAX_LINE,
    MAX_NOTE,
    MAX_POINT,
    MAX_REASON,
    Evidence,
    FindingOutcome,
    MarkedKind,
    PointKind,
)
from benethos_officina_common.texts import MAX_NAME
from benethos_officina_worker.tools.surroundings import Context, Surroundings
from benethos_officina_worker.tools.texts import refuse_unfit
from benethos_officina_worker.tools.tree import id_of


async def mark_point(
    context: Context,
    kind: MarkedKind,
    text: str,
    reason: str,
    line: str,
    evidence: list[Evidence] | None = None,
    corrects: int | None = None,
) -> str:
    """Keep a point that would cost the next one time to find out again.

    It goes into your own memory. At your end the level above gets it and decides
    whether to take it in. The answer names the number of the point.

    Args:
        kind: What it is. A finding says that something is wrong or missing.
        text: The point in a few sentences. It has to make sense without your task.
        reason: Why it matters.
        line: What a later agent needs the point for, in one line of at most 120
            characters, such as "Read before you change how a fee is rounded." A later
            agent sees this line first and decides by it whether to read the point.
        evidence: What it rests on, at most five things: the path of a file with the
            line, a commit, a run, or what somebody said.
        corrects: The number of a point above you that is wrong. Yours takes its place
            when it gets there.
    """
    refuse_unfit("text", text, MAX_POINT)
    line = _in_one_line(line)
    fields = {
        "point_kind": kind,
        "text": text,
        "line": line,
        "reason": reason,
        "evidence": _evidence(evidence or []),
        "corrects": corrects,
    }
    _refuse_long_reason(reason)
    given = [text, line, reason, *(one.text for one in evidence or [])]
    refuse_credential(context, given)
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "mark_point", **fields
    )


def take_kinds(kinds: Collection[MarkedKind]) -> ToolPrepareFunc[Surroundings]:
    """Return what leaves the kinds that are not in use out of ``mark_point``."""

    async def prepare(context: Context, tool: ToolDefinition) -> ToolDefinition:
        schema = deepcopy(tool.parameters_json_schema)
        schema["properties"]["kind"]["enum"] = [str(one) for one in kinds]
        return replace(tool, parameters_json_schema=schema)

    return prepare


async def change_point(
    context: Context,
    point: int,
    text: str | None = None,
    reason: str | None = None,
    line: str | None = None,
    evidence: list[Evidence] | None = None,
) -> str:
    """Word a point of your own memory anew. What you leave out stays as it is.

    A coordinator changes its notes with it too. A note has a text alone.

    Args:
        point: The number of the point.
        text: The whole new text.
        reason: The new reason.
        line: The new line that says what a later agent needs the point for. Give one
            when the old line does not fit the new text.
        evidence: Everything that it rests on, in place of what stands there.
    """
    if text is not None:
        refuse_unfit("text", text, MAX_NOTE)
    _refuse_long_reason(reason or "")
    line = None if line is None else _in_one_line(line)
    given = [text or "", line or "", reason or ""]
    given += [one.text for one in evidence or []]
    refuse_credential(context, given)
    fields = {
        "point": point,
        "text": text,
        "line": line,
        "reason": reason,
        "evidence": None if evidence is None else _evidence(evidence),
    }
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "change_point", **fields
    )


async def take_back_point(context: Context, point: int, reason: str) -> str:
    """Take back a point of your own memory that is wrong or needed no more.

    A coordinator takes back its notes with it too.

    Args:
        point: The number of the point.
        reason: Why you take it back.
    """
    _refuse_long_reason(reason)
    refuse_credential(context, [reason])
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "take_back_point", point=point, reason=reason
    )


async def search_memory(context: Context, words: str) -> str:
    """Search what other agents found out: the points of the levels above you.

    It finds a point that holds at least half of the words, or a part of a longer word.

    Args:
        words: A few words that such a point would hold.
    """
    refuse_unfit("search", words, MAX_NAME)
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "search_memory", words=words
    )


async def list_points(
    context: Context,
    level: Literal["own", "tree", "thread", "project", "offered"],
    kind: PointKind | None = None,
    after: int | None = None,
) -> str:
    """List the points of one level of the memory, the newest first.

    Args:
        level: Whose points: your own, those of the agents above you in the tree of this
            run, those of this thread, or those of the project. Only a coordinator reads
            those that threads offer to the project. Its notes lie in its thread.
        kind: Leaves only the points of this kind.
        after: The number of the last point that you have, to go on behind it.
    """
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id),
        "list_points",
        level=level,
        point_kind=kind,
        after=after,
    )


async def read_point(context: Context, point: int) -> str:
    """Read a point whole, with its reason, what it rests on and where it came from.

    A point that was taken in names the one that it was made from. You can read that
    one too.

    Args:
        point: The number of the point.
    """
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "read_point", point=point
    )


async def read_child(context: Context, agent_id: str, after: int | None = None) -> str:
    """List the points of an agent that you spawned.

    Args:
        agent_id: The id of the agent.
        after: The number of the last point that you have, to go on behind it.
    """
    child = id_of(agent_id)
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "read_child", child=child, after=after
    )


async def take_in_point(
    context: Context,
    point: int,
    text: str | None = None,
    line: str | None = None,
    reason: str = "",
    replaces: int | None = None,
) -> str:
    """Take a point that was handed to you into your memory.

    That is a point of an agent that you spawned. At your end the level above you gets
    it. What you do not take in goes no further. It stays in the archive. A coordinator
    takes what a thread offers into the memory of the project.

    Args:
        point: The number of the point, as you were told it.
        text: The point in fewer or better words. Without it the words stay.
        line: What a later agent needs the point for, in one line of at most 120
            characters. Without it the old line stays. Give a new one when the new text
            says something else than the old one, or when the point has none.
        reason: Why you take it in.
        replaces: The number of a point of your memory that this one takes the place of.
    """
    if text is not None:
        refuse_unfit("text", text, MAX_POINT)
    _refuse_long_reason(reason)
    line = None if line is None else _in_one_line(line)
    refuse_credential(context, [text or "", line or "", reason])
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id),
        "take_in_point",
        point=point,
        text=text,
        line=line,
        reason=reason,
        replaces=replaces,
    )


async def leave_points(context: Context, points: list[int], reason: str) -> str:
    """Leave points that were handed to you, since nobody later needs them.

    Args:
        points: The numbers of the points, at most twenty.
        reason: Why you leave them.
    """
    if not points:
        return "You named no point, so nothing was left."
    refuse_unfit("reason", reason, MAX_REASON)
    refuse_credential(context, [reason])
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "leave_points", points=tuple(points), reason=reason
    )


async def mark_out_of_date(context: Context, point: int, reason: str) -> str:
    """Say that an entry of the memory of the project does not hold any more.

    No agent reads it from then on. When a new point takes its place, name it as
    ``replaces`` of take_in_point instead.

    Args:
        point: The number of the entry.
        reason: Why it does not hold.
    """
    refuse_unfit("reason", reason, MAX_REASON)
    refuse_credential(context, [reason])
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id), "mark_out_of_date", point=point, reason=reason
    )


async def ask_about_point(
    context: Context,
    point: int,
    question: str,
    against: int | None = None,
    against_instructions: bool = False,
) -> str:
    """Leave the decision on an offered point to a person, and go on.

    Nothing waits for the answer. A later run of yours is told of it.

    Args:
        point: The number of the point.
        question: Why you are unsure, in words that a person understands without having
            read the point before.
        against: The number of the entry that the point speaks against.
        against_instructions: Whether it speaks against the instructions of the project.
    """
    refuse_unfit("question", question, MAX_REASON)
    refuse_credential(context, [question])
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id),
        "ask_about_point",
        point=point,
        text=question,
        against=against,
        against_instructions=against_instructions,
    )


async def set_outcome(
    context: Context, point: int, outcome: FindingOutcome, reason: str
) -> str:
    """Say what became of a finding.

    It is one of an agent that you spawned, or one that an earlier run left to your
    thread. The first kind is taken into your memory as well, when you did not do so
    before. The second kind is for the first agent of a run alone.

    Args:
        point: The number of the finding.
        outcome: settled when it is mended, dropped when it is wrong or stays as it is,
            open when somebody still has to look at it.
        reason: What was done, or why nothing is.
    """
    _refuse_long_reason(reason)
    refuse_credential(context, [reason])
    return await context.deps.tree.ask_memory(
        str(context.tool_call_id),
        "set_outcome",
        point=point,
        outcome=outcome,
        reason=reason,
    )


def _in_one_line(line: str) -> str:
    """Return the line of a point without a line break, or refuse it."""
    line = " ".join(line.split())
    refuse_unfit("line", line, MAX_LINE)
    return line


def _evidence(given: list[Evidence]) -> tuple[Evidence, ...]:
    if len(given) > MAX_EVIDENCE:
        raise ToolFailed(f"Name at most {MAX_EVIDENCE} things that it rests on.")
    return tuple(given)


def _refuse_long_reason(reason: str) -> None:
    if len(reason) > MAX_REASON:
        raise ToolFailed(f"The reason is longer than {MAX_REASON} characters.")


def refuse_credential(context: Context, texts: Iterable[str]) -> None:
    """Refuse the credential for the remote. The server looks for other secrets."""
    strike = context.deps.strike
    if strike is not None and any(strike(text) != text for text in texts):
        raise ToolFailed("The text holds the credential for the remote.")

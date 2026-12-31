"""How an agent ends its run when the server needs more than its answer.

The coordinator of a project gives its answer and a summary of the run in one call. A
run that folds gives the summary of the conversation. The server keeps both for the
later runs of the console.

The agent that sorts the memory of a project by subject gives that directory.

An agent that brings a result together with the start of a project says how that went,
and the one that checks it gives a verdict. The server acts on it.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic_ai import ModelRetry
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.memory import Subject
from benethos_officina_common.messaging.outcomes import (
    Checked,
    Joined,
    Outcome,
    Tests,
    Verdict,
)
from benethos_officina_worker.tools.surroundings import Context
from benethos_officina_worker.tools.texts import refuse_unfit

# How often an agent can try again when a text is refused.
MAX_TRIES = 4


@dataclass(frozen=True)
class Ended:
    """The answer of an agent, and what the server acts on."""

    answer: str
    outcome: Outcome


async def end_run(context: Context, answer: str, summary: str) -> str:
    """End your run with your answer and a summary of the run.

    Args:
        answer: What the person reads.
        summary: What your later runs have to know of this one. They do not get the
            run itself.
    """
    try:
        refuse_unfit("answer", answer)
        refuse_unfit("summary", summary)
        await context.deps.tree.ask_console(
            str(context.tool_call_id), "summarize_run", text=summary
        )
    except ToolFailed as refused:
        # The answer counts more. It stands in for the summary then.
        if not context.last_attempt:
            raise ModelRetry(str(refused)) from None
    return answer


async def end_fold(context: Context, summary: str) -> str:
    """End this run with the new summary of the conversation.

    Args:
        summary: What your later runs have to know of all the runs that it folds.
    """
    try:
        refuse_unfit("summary", summary)
        await context.deps.tree.ask_console(
            str(context.tool_call_id), "summarize_conversation", text=summary
        )
    except ToolFailed as refused:
        # The later runs then get every summary, as before.
        if not context.last_attempt:
            raise ModelRetry(str(refused)) from None
        return f"Nothing was folded. {refused}"
    return "The summary of the conversation is written."


async def end_directory(context: Context, subjects: list[Subject]) -> str:
    """End your run with the directory of the memory by subject.

    The server writes its text from the subjects and checks the size.

    Args:
        subjects: All subjects, at most 40, in the order in which they are read. The
            directory before is replaced as a whole.
    """
    try:
        return await context.deps.tree.ask_memory(
            str(context.tool_call_id), "write_directory", subjects=tuple(subjects)
        )
    except ToolFailed as refused:
        raise ModelRetry(str(refused)) from None


async def end_joining(answer: str, start_is_in: bool, tests: Tests) -> Ended:
    """End your run and say how it went.

    Args:
        answer: What you did, which files had a conflict and how you solved each one.
            When you gave up, why.
        start_is_in: Whether your last commit holds both the start and the work of
            this thread.
        tests: "passed" when the tests ran after the merge and all passed. "failed" when
            one ran and failed. "not_run" when there are some and they could not run.
            Your answer then says why. "none" when the project has none.
    """
    _refuse_empty("answer", answer)
    return Ended(answer, Joined(start_is_in=start_is_in, tests=tests))


async def end_check(verdict: Verdict, reason: str) -> Ended:
    """End your run with your verdict.

    Args:
        verdict: "yes" when nothing of either side is lost or broken. "no" when
            something is. "unsure" when you cannot say.
        reason: What you looked at and what you found, with file and line.
    """
    _refuse_empty("reason", reason)
    return Ended(reason, Checked(verdict=verdict))


def _refuse_empty(name: str, text: str) -> None:
    try:
        refuse_unfit(name, text)
    except ToolFailed as refused:
        raise ModelRetry(str(refused)) from None

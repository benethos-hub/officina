"""How the coordinator of a project ends its run.

It gives its answer and a summary of the run in one call. A run that folds gives the
summary of the conversation. The server keeps both for the later runs of the console.
"""

from __future__ import annotations

from pydantic_ai import ModelRetry
from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.tools.surroundings import Context
from agent_xt_agents.tools.texts import refuse_unfit

# How often a coordinator can try again when a text is refused.
MAX_TRIES = 4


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

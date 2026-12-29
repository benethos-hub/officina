"""The tools for the tree: spawn an agent, ask the level above and answer."""

from __future__ import annotations

from uuid import UUID

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.tools.surroundings import Context
from agent_xt_common.texts import MAX_TEXT


async def spawn_agent(
    context: Context, type: str, task: str, workflow: str | None = None
) -> str:
    """Spawn an agent that works on a part of your task and get its result.

    The new agent knows nothing but its task, so the task must say everything.
    Agents that you spawn in the same answer work at the same time.

    Args:
        type: The type of the new agent.
        task: What the new agent is to do.
        workflow: The name of the workflow that it is to lead, if any.
    """
    _refuse_unfit("task", task)
    call_id = str(context.tool_call_id)
    return await context.deps.tree.spawn(call_id, type, task, workflow)


async def ask_above(context: Context, question: str, tried: str) -> str:
    """Ask who gave you the task, when you cannot go on without an answer.

    Try to find the answer yourself first. Ask one question at a time.

    Args:
        question: The question. It must make sense without anything else.
        tried: What you did to find the answer yourself.
    """
    _refuse_unfit("question", question)
    _refuse_unfit("text on what you tried", tried)
    message = {"kind": "question", "text": question, "tried": tried}
    return await context.deps.tree.send(str(context.tool_call_id), message)


async def answer_agent(context: Context, agent_id: str, answer: str) -> str:
    """Answer the question of an agent that you spawned and get its result.

    When you do not know the answer either, use ask_above first.

    Args:
        agent_id: The id of the agent that asked.
        answer: The answer.
    """
    _refuse_unfit("answer", answer)
    try:
        child_id = UUID(agent_id)
    except ValueError:
        raise ToolFailed("The id of the agent is not valid.") from None
    message = {"kind": "answer", "to": child_id, "text": answer}
    return await context.deps.tree.send(str(context.tool_call_id), message)


def _refuse_unfit(name: str, text: str) -> None:
    """Tell the model when a text is empty or too long."""
    if not text.strip():
        raise ToolFailed(f"The {name} is empty.")
    if len(text) > MAX_TEXT:
        raise ToolFailed(f"The {name} is longer than {MAX_TEXT} characters.")

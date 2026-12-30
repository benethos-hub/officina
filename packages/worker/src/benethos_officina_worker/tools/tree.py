"""The tools for the tree: spawn an agent, ask the level above and answer."""

from __future__ import annotations

from uuid import UUID

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_worker.tools.surroundings import Context
from benethos_officina_worker.tools.texts import refuse_unfit


async def spawn_agent(
    context: Context,
    type: str,
    task: str,
    workflow: str | None = None,
    begin_from: str | None = None,
) -> str:
    """Spawn an agent that works on a part of your task and get its result.

    The new agent knows nothing but its task, so the task must say everything.
    Agents that you spawn in the same answer work at the same time.

    Args:
        type: The type of the new agent.
        task: What the new agent is to do.
        workflow: The name of the workflow that it is to lead, if any.
        begin_from: The id of an agent that has finished and changed files. The new
            agent then begins with that work. Without it, it begins with the files as
            they were at the start and does not see the work of any other agent. Leave
            it out when you have a copy of the files yourself. The new agent then begins
            with what you committed last, or it works in your copy.
    """
    refuse_unfit("task", task)
    work_of = None if begin_from is None else id_of(begin_from)
    call_id = str(context.tool_call_id)
    return await context.deps.tree.spawn(call_id, type, task, workflow, work_of)


async def ask_above(context: Context, question: str, tried: str) -> str:
    """Ask who gave you the task, when you cannot go on without an answer.

    Try to find the answer yourself first. Ask one question at a time.

    Args:
        question: The question. It must make sense without anything else.
        tried: What you did to find the answer yourself.
    """
    refuse_unfit("question", question)
    refuse_unfit("text on what you tried", tried)
    message = {"kind": "question", "text": question, "tried": tried}
    return await context.deps.tree.send(str(context.tool_call_id), message)


async def answer_agent(context: Context, agent_id: str, answer: str) -> str:
    """Answer the question of an agent that you spawned and get its result.

    When you do not know the answer either, use ask_above first.

    Args:
        agent_id: The id of the agent that asked.
        answer: The answer.
    """
    refuse_unfit("answer", answer)
    message = {"kind": "answer", "to": id_of(agent_id), "text": answer}
    return await context.deps.tree.send(str(context.tool_call_id), message)


def id_of(given: str) -> UUID:
    """Return the id of an agent as a model gave it, or tell the model."""
    try:
        return UUID(given)
    except ValueError:
        raise ToolFailed("The id of the agent is not valid.") from None

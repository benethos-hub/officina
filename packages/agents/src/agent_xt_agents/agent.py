"""Build an agent from its type."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from pydantic_ai import Agent, DeferredToolRequests, RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models import Model

from agent_xt_agents import files
from agent_xt_agents.tree import Tree
from agent_xt_common.agent_types import Tool
from agent_xt_common.texts import MAX_TEXT
from agent_xt_common.turns import Briefing


@dataclass(frozen=True)
class Surroundings:
    """What the tools of an agent work on."""

    directory: Path
    tree: Tree


# An agent ends a turn with its result or with calls that wait.
Output = str | DeferredToolRequests
RunnableAgent = Agent[Surroundings, Output]
_Context = RunContext[Surroundings]


def build_agent(briefing: Briefing, model: Model) -> RunnableAgent:
    """Build an agent of the type that a briefing names."""
    kind = briefing.type
    agent = Agent(
        model,
        name=kind.name,
        deps_type=Surroundings,
        output_type=[str, DeferredToolRequests],
        instructions=_instructions(briefing),
    )
    for name in kind.tools:
        agent.tool(_TOOLS[name])
    agent.tool(ask_above)
    if briefing.spawns:
        agent.tool(spawn_agent)
        agent.tool(answer_agent)
    return agent


def _instructions(briefing: Briefing) -> str:
    parts = [briefing.type.instructions]
    if briefing.workflow is not None:
        parts.append(f"Work in this way:\n\n{briefing.workflow.instructions}")
    if briefing.spawns:
        types = [f"- {one.name}: {one.description}" for one in briefing.spawns]
        parts.append("\n".join(["You can spawn agents of these types:", *types]))
    if briefing.workflows:
        workflows = [
            f"- {one.name}, led by {one.lead}: {one.description}"
            for one in briefing.workflows
        ]
        parts.append("\n".join(["You can choose these workflows:", *workflows]))
    return "\n\n".join(parts)


async def read_file(context: _Context, path: str) -> str:
    """Read a text file of the working directory.

    Args:
        path: The path of the file, relative to the working directory.
    """
    try:
        return files.read_text(context.deps.directory, path)
    except files.FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def list_folder(context: _Context, path: str = ".") -> str:
    """List the files and folders in a folder of the working directory.

    Args:
        path: The path of the folder, relative to the working directory.
    """
    try:
        return files.list_folder(context.deps.directory, path)
    except files.FileRefusedError as error:
        raise ToolFailed(str(error)) from None


async def spawn_agent(
    context: _Context, type: str, task: str, workflow: str | None = None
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


async def ask_above(context: _Context, question: str, tried: str) -> str:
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


async def answer_agent(context: _Context, agent_id: str, answer: str) -> str:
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


_TOOLS: dict[Tool, Callable[[_Context, str], Awaitable[str]]] = {
    "read_file": read_file,
    "list_folder": list_folder,
}

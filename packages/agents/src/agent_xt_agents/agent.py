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
from agent_xt_common.agent_types import AgentType, Tool
from agent_xt_common.texts import MAX_TEXT
from agent_xt_common.turns import TypeChoice


@dataclass(frozen=True)
class Surroundings:
    """What the tools of an agent work on."""

    directory: Path
    tree: Tree


# An agent ends a turn with its result or with calls that wait.
Output = str | DeferredToolRequests
RunnableAgent = Agent[Surroundings, Output]
_Context = RunContext[Surroundings]


def build_agent(
    kind: AgentType, choices: tuple[TypeChoice, ...], model: Model
) -> RunnableAgent:
    """Build an agent of a type. ``choices`` are the types it may spawn."""
    agent = Agent(
        model,
        name=kind.name,
        deps_type=Surroundings,
        output_type=[str, DeferredToolRequests],
        instructions=_instructions(kind, choices),
    )
    for name in kind.tools:
        agent.tool(_TOOLS[name])
    agent.tool(ask_above)
    if choices:
        agent.tool(spawn_agent)
        agent.tool(answer_agent)
    return agent


def _instructions(kind: AgentType, choices: tuple[TypeChoice, ...]) -> str:
    if not choices:
        return kind.instructions
    lines = [kind.instructions, "", "You can spawn agents of these types:"]
    lines += [f"- {choice.name}: {choice.description}" for choice in choices]
    return "\n".join(lines)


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


async def spawn_agent(context: _Context, type: str, task: str) -> str:
    """Spawn an agent that works on a part of your task and get its result.

    The new agent knows nothing but its task, so the task must say everything.
    Agents that you spawn in the same answer work at the same time.

    Args:
        type: The type of the new agent.
        task: What the new agent is to do.
    """
    _refuse_unfit("task", task)
    return await context.deps.tree.spawn(str(context.tool_call_id), type, task)


async def ask_above(context: _Context, question: str, tried: str) -> str:
    """Ask who gave you the task, when you cannot go on without an answer.

    Try to find the answer yourself first. Ask one question at a time.

    Args:
        question: The question. It must make sense without anything else.
        tried: What you did to find the answer yourself.
    """
    _refuse_unfit("question", question)
    _refuse_unfit("text on what you tried", tried)
    return await context.deps.tree.ask(str(context.tool_call_id), question, tried)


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
    return await context.deps.tree.answer(str(context.tool_call_id), child_id, answer)


def _refuse_unfit(name: str, text: str) -> None:
    if not text.strip():
        raise ToolFailed(f"The {name} is empty.")
    if len(text) > MAX_TEXT:
        raise ToolFailed(f"The {name} is longer than {MAX_TEXT} characters.")


_TOOLS: dict[Tool, Callable[[_Context, str], Awaitable[str]]] = {
    "read_file": read_file,
    "list_folder": list_folder,
}

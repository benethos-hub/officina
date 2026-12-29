"""Build an agent from its type."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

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
    if choices:
        agent.tool(spawn_agent)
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
    if not task.strip():
        raise ToolFailed("The task is empty.")
    if len(task) > MAX_TEXT:
        raise ToolFailed(f"The task is longer than {MAX_TEXT} characters.")
    return await context.deps.tree.spawn(str(context.tool_call_id), type, task)


_TOOLS: dict[Tool, Callable[[_Context, str], Awaitable[str]]] = {
    "read_file": read_file,
    "list_folder": list_folder,
}

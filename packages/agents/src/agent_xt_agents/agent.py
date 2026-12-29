"""Build an agent from its type."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models import Model

from agent_xt_agents import files
from agent_xt_common.agent_types import AgentType, Tool


def build_agent(kind: AgentType, model: Model) -> Agent[Path, str]:
    """Build the agent. Its dependency is the working directory."""
    agent = Agent(model, name=kind.name, deps_type=Path, instructions=kind.instructions)
    for name in kind.tools:
        agent.tool(_TOOLS[name])
    return agent


def read_file(context: RunContext[Path], path: str) -> str:
    """Read a text file of the working directory.

    Args:
        path: The path of the file, relative to the working directory.
    """
    try:
        return files.read_text(context.deps, path)
    except files.FileRefusedError as error:
        raise ToolFailed(str(error)) from None


def list_folder(context: RunContext[Path], path: str = ".") -> str:
    """List the files and folders in a folder of the working directory.

    Args:
        path: The path of the folder, relative to the working directory.
    """
    try:
        return files.list_folder(context.deps, path)
    except files.FileRefusedError as error:
        raise ToolFailed(str(error)) from None


_TOOLS: dict[Tool, Callable[[RunContext[Path], str], str]] = {
    "read_file": read_file,
    "list_folder": list_folder,
}

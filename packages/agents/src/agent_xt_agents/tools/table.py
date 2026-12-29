"""Which tools an agent gets.

A new tool is a function in a module of this folder and a line in ``_TOOLS``.
Its name also stands in the shared contract, in ``agent_types.Tool``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from agent_xt_agents.tools.changes import change_file, write_file
from agent_xt_agents.tools.commands import run_command
from agent_xt_agents.tools.files import list_folder, read_file
from agent_xt_agents.tools.tree import answer_agent, ask_above, spawn_agent
from agent_xt_agents.tools.web import read_page, search_web
from agent_xt_common.descriptions.agent_types import Tool
from agent_xt_common.messaging.turns import Briefing

ToolFunction = Callable[..., Awaitable[str]]

_TOOLS: dict[Tool, ToolFunction] = {
    "read_file": read_file,
    "list_folder": list_folder,
    "write_file": write_file,
    "change_file": change_file,
    "run_command": run_command,
    "search_web": search_web,
    "read_page": read_page,
}


def tools_for(briefing: Briefing) -> list[ToolFunction]:
    """Return the tools that the type names, and those for the tree."""
    tools = [_TOOLS[name] for name in briefing.type.tools]
    tools.append(ask_above)
    if briefing.spawns:
        tools += [spawn_agent, answer_agent]
    return tools

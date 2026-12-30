"""Which version of each file of the project an agent knows.

A whole file that it saves has to come right after that version. Otherwise it would take
out what others saved meanwhile. The agent can wait in between, for a person or for
another agent. So the stored steps hold the versions, and a later turn begins with them.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ToolReturn, ToolReturnPart
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from benethos_officina_worker.tools.surroundings import Surroundings

_KEY: Final = "versions"


@dataclass
class Noted(WrapperToolset[Surroundings]):
    """The same tools. A result carries the versions that the agent knows since then.

    The model does not see them.
    """

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[Surroundings],
        tool: ToolsetTool[Surroundings],
    ) -> object:
        before = dict(ctx.deps.versions)
        result = await super().call_tool(name, tool_args, ctx, tool)
        new = dict(ctx.deps.versions.items() - before.items())
        return ToolReturn(result, metadata={_KEY: new}) if new else result


def versions_in(messages: Iterable[ModelMessage]) -> dict[str, int]:
    """Return the versions that stored messages carry. Of each file the last counts."""
    found: dict[str, int] = {}
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolReturnPart) and isinstance(part.metadata, dict):
                found |= part.metadata.get(_KEY, {})
    return found

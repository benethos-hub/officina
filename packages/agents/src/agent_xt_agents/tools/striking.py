"""Strikes a credential from what the tools give back."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from agent_xt_agents.tools.surroundings import Surroundings


@dataclass
class Struck(WrapperToolset[Surroundings]):
    """The same tools. No result holds the credential for the remote.

    Everything else takes a result from here: the next request to the model, the
    stored step, the event and the log.
    """

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[Surroundings],
        tool: ToolsetTool[Surroundings],
    ) -> str:
        strike = ctx.deps.strike
        try:
            # Every tool of this package returns a text.
            result = str(await super().call_tool(name, tool_args, ctx, tool))
        except ToolFailed as error:
            if strike is None:
                raise
            raise ToolFailed(strike(error.message)) from None
        return result if strike is None else strike(result)

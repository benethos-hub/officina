"""Strikes a credential from what the tools give back."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from benethos_officina_worker.tools.surroundings import Surroundings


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
    ) -> object:
        strike = ctx.deps.strike
        try:
            result = await super().call_tool(name, tool_args, ctx, tool)
        except ToolFailed as error:
            if strike is None:
                raise
            raise ToolFailed(strike(error.message)) from None
        if strike is None:
            return result
        if isinstance(result, list):
            # A picture stands behind its text. It was written anew from its points.
            return [strike(one) if isinstance(one, str) else one for one in result]
        return strike(str(result))

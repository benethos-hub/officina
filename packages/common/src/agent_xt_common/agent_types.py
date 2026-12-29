"""What makes an agent of a type: its model, its tools and its instructions."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from agent_xt_common.messages import Message
from agent_xt_common.texts import BoundedText, GivenId

# The tools that a type can name. An agent gets the tools to spawn, to answer
# and to ask a larger model from the fields ``spawns`` and ``adviser``.
Tool = Literal["read_file", "list_folder"]


class AgentType(Message):
    name: GivenId
    # One sentence for the agent that chooses a type.
    description: Annotated[BoundedText, Field(min_length=1)]
    # The logical name of its model.
    model: GivenId
    tools: tuple[Tool, ...]
    # The names of the types that it may spawn.
    spawns: tuple[GivenId, ...]
    # The logical name of the larger model that it may ask.
    adviser: GivenId | None
    instructions: Annotated[BoundedText, Field(min_length=1)]

"""A way to work on one kind of problem, for the agent that leads it."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from agent_xt_common.messages import Message
from agent_xt_common.texts import BoundedText, GivenId


class Workflow(Message):
    name: GivenId
    # One sentence on the kind of problem, for the agent that chooses.
    description: Annotated[BoundedText, Field(min_length=1)]
    # The name of the type of the agent that leads it.
    lead: GivenId
    # The name of the type that checks the work, when the server starts both by itself.
    reviewer: GivenId | None = None
    instructions: Annotated[BoundedText, Field(min_length=1)]

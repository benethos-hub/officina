"""A way to work on one kind of problem, for the agent that leads it."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from benethos_officina_common.messages import Message
from benethos_officina_common.texts import BoundedText, GivenId


# The server stores it for the agents that lead it, and reads it with this class. It
# cannot read one that names a field that is gone from here, or one that lacks a field
# without a default. Such a change raises the revision of the tables.
class Workflow(Message):
    name: GivenId
    # One sentence on the kind of problem, for the agent that chooses.
    description: Annotated[BoundedText, Field(min_length=1)]
    # The name of the type of the agent that leads it.
    lead: GivenId
    # The name of the type that checks the work, when the server starts both by itself.
    reviewer: GivenId | None = None
    instructions: Annotated[BoundedText, Field(min_length=1)]

"""A text that agents of several types share, and what an agent has to have for it."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from benethos_officina_common.descriptions.agent_types import AgentType, Tool
from benethos_officina_common.texts import BoundedText, GivenId


class When(BaseModel):
    """What an agent has to have for a part. Everything that is named has to hold."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tools: tuple[Tool, ...] = ()
    without_tools: tuple[Tool, ...] = ()
    # The types that it can spawn.
    spawns: tuple[GivenId, ...] = ()
    # Whether its commands have a network, and whether they work with a remote.
    network: bool | None = None
    remote: bool | None = None
    # Whether it keeps a memory, however far it reads there.
    memory: bool | None = None
    talks_to_person: bool | None = None
    # Whether its project has a repository. The others are about its type.
    repository: bool | None = None

    def fits(self, kind: AgentType, *, repository: bool) -> bool:
        """Say whether an agent of a type gets the part."""
        has = {
            "network": kind.network,
            "remote": kind.remote,
            "memory": kind.memory != "none",
            "talks_to_person": kind.talks_to_person,
            "repository": repository,
        }
        return (
            set(self.tools) <= set(kind.tools)
            and not set(self.without_tools) & set(kind.tools)
            and set(self.spawns) <= set(kind.spawns)
            and all(getattr(self, name) in (None, one) for name, one in has.items())
        )


class Part(BaseModel):
    """A text that stands behind the one of the type."""

    model_config = ConfigDict(frozen=True)

    name: GivenId
    # One sentence for a reader.
    description: Annotated[BoundedText, Field(min_length=1)]
    # Where it stands among the others. No two have the same place.
    place: int
    when: When
    instructions: Annotated[BoundedText, Field(min_length=1)]


def text_for(parts: Iterable[Part], kind: AgentType, *, repository: bool) -> str | None:
    """Return what an agent of a type shares with others, or ``None`` for nothing."""
    texts = [
        one.instructions for one in parts if one.when.fits(kind, repository=repository)
    ]
    return "\n\n".join(texts) or None

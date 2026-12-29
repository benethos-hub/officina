"""The agent types that the server knows.

They are read once, at the start of the server. A file that is wrong stops
the start.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from agent_xt_common.agent_types import AgentType, Tool
from agent_xt_common.turns import TypeChoice
from agent_xt_server.data.description_files import (
    Description,
    DescriptionError,
    read_folder,
)

__all__ = ["Catalog", "DescriptionError", "read_catalog"]

# The type of the first agent of a run.
ROOT_TYPE = "reader"


class _TypeHead(BaseModel):
    """The fields in the head of a file that describes an agent type."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    model: str
    tools: tuple[Tool, ...] = ()
    spawns: tuple[str, ...] = ()
    adviser: str | None = None


class Catalog:
    """The agent types by their names."""

    def __init__(self, types: Sequence[AgentType]) -> None:
        self._types = {one.name: one for one in types}

    @property
    def root(self) -> AgentType:
        return self._types[ROOT_TYPE]

    def type(self, name: str) -> AgentType | None:
        return self._types.get(name)

    def choices(self, names: Sequence[str]) -> tuple[TypeChoice, ...]:
        """Describe types to an agent that chooses one of them."""
        return tuple(
            TypeChoice(name=name, description=self._types[name].description)
            for name in names
            if name in self._types
        )


def read_catalog(folder: Path) -> Catalog:
    """Read the types below a folder, or raise ``DescriptionError``."""
    types: dict[str, AgentType] = {}
    files: dict[str, str] = {}
    for described in read_folder(folder / "agent-types"):
        one = _type(described)
        if one.name in types:
            raise DescriptionError(
                f"The files {files[one.name]} and {described.file} have the same name"
                f" {one.name}."
            )
        types[one.name] = one
        files[one.name] = described.file
    for one in types.values():
        for spawned in one.spawns:
            if spawned not in types:
                raise DescriptionError(
                    f"The file {files[one.name]} names the unknown type {spawned}."
                )
    if ROOT_TYPE not in types:
        raise DescriptionError(f"There is no agent type {ROOT_TYPE}.")
    return Catalog(list(types.values()))


def _type(described: Description) -> AgentType:
    try:
        head = _TypeHead.model_validate(described.head)
        return AgentType(**dict(head), instructions=described.body)
    except ValidationError as error:
        raise DescriptionError(_about(described, error)) from None


def _about(described: Description, error: ValidationError) -> str:
    """Name the first field that is wrong and why."""
    first = error.errors(include_input=False, include_url=False)[0]
    field = first["loc"][0] if first["loc"] else "head"
    if field == "instructions":
        return (
            f"The file {described.file} has a body that cannot be used: it is empty"
            " or too long."
        )
    return f"The field {field} of the file {described.file} is wrong: {first['msg']}."

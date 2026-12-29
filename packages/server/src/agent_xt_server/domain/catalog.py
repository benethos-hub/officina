"""The agent types and the workflows that the server knows.

They are read once, at the start of the server. A file that is wrong stops
the start.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from agent_xt_common.descriptions.agent_types import AgentType, Tool
from agent_xt_common.descriptions.workflows import Workflow
from agent_xt_common.messaging.turns import TypeChoice, WorkflowChoice
from agent_xt_server.data.description_files import (
    Description,
    DescriptionError,
    read_folder,
)

__all__ = ["Catalog", "DescriptionError", "read_catalog"]

# The type of the first agent of a run that names none.
ROOT_TYPE = "dispatcher"


class _TypeHead(BaseModel):
    """The fields in the head of a file that describes an agent type."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    model: str
    tools: tuple[Tool, ...] = ()
    spawns: tuple[str, ...] = ()


class _WorkflowHead(BaseModel):
    """The fields in the head of a file that describes a workflow."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    lead: str


class Catalog:
    """The agent types and the workflows by their names."""

    def __init__(
        self, types: Sequence[AgentType], workflows: Sequence[Workflow] = ()
    ) -> None:
        self._types = {one.name: one for one in types}
        self._workflows = {one.name: one for one in workflows}

    @property
    def root(self) -> AgentType:
        return self._types[ROOT_TYPE]

    def type(self, name: str) -> AgentType | None:
        return self._types.get(name)

    def workflow(self, name: str | None) -> Workflow | None:
        return None if name is None else self._workflows.get(name)

    def choices(self, names: Sequence[str]) -> tuple[TypeChoice, ...]:
        """Describe types to an agent that chooses one of them."""
        return tuple(
            TypeChoice(name=name, description=self._types[name].description)
            for name in names
            if name in self._types
        )

    def workflows_led_by(self, names: Sequence[str]) -> tuple[WorkflowChoice, ...]:
        """Describe the workflows that agents of these types lead."""
        return tuple(
            WorkflowChoice(name=one.name, description=one.description, lead=one.lead)
            for one in self._workflows.values()
            if one.lead in names
        )


def read_catalog(folder: Path) -> Catalog:
    """Read what lies below a folder, or raise ``DescriptionError``."""
    types = _by_name(folder / "agent-types", _type)
    workflows = _by_name(folder / "workflows", _workflow)
    for file, kind in types.values():
        for spawned in kind.spawns:
            _refuse_unknown_type(file, spawned, types)
    for file, workflow in workflows.values():
        _refuse_unknown_type(file, workflow.lead, types)
    if ROOT_TYPE not in types:
        raise DescriptionError(f"There is no agent type {ROOT_TYPE}.")
    return Catalog(
        [kind for _, kind in types.values()],
        [workflow for _, workflow in workflows.values()],
    )


def _by_name[Described: AgentType | Workflow](
    folder: Path, read: Callable[[Description], Described]
) -> dict[str, tuple[str, Described]]:
    """Read a folder. Return the file and what it describes for each name."""
    found: dict[str, tuple[str, Described]] = {}
    for description in read_folder(folder):
        try:
            one = read(description)
        except ValidationError as error:
            raise DescriptionError(_about(description, error)) from None
        if one.name in found:
            raise DescriptionError(
                f"The files {found[one.name][0]} and {description.file} have the same"
                f" name {one.name}."
            )
        found[one.name] = (description.file, one)
    return found


def _refuse_unknown_type(file: str, name: str, types: Container[str]) -> None:
    if name not in types:
        raise DescriptionError(f"The file {file} names the unknown type {name}.")


def _type(described: Description) -> AgentType:
    head = _TypeHead.model_validate(described.head)
    return AgentType(**dict(head), instructions=described.body)


def _workflow(described: Description) -> Workflow:
    head = _WorkflowHead.model_validate(described.head)
    return Workflow(**dict(head), instructions=described.body)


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

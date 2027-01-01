"""The agent types, their shared parts, the checks and the workflows of the server.

They are read once, at the start of the server. A file that is wrong stops
the start. A skill that is wrong does not.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping, Sequence
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from benethos_officina_common.descriptions.agent_types import (
    CHANGING_TOOLS,
    MEMORY_TOOLS,
    OUTSIDE_TOOLS,
    AgentType,
    Effort,
    MemoryReach,
    Place,
    Tool,
)
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.turns import TypeChoice, WorkflowChoice
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_server.data.description_files import (
    Description,
    DescriptionError,
    read_file,
    read_folder,
)
from benethos_officina_server.domain.parts import Part, When, text_for
from benethos_officina_server.domain.skills import Skills, read_skills
from benethos_officina_server.domain.ways_out import ways_out

Described = TypeVar("Described", bound=AgentType | Workflow | Check | Part)

__all__ = ["Catalog", "DescriptionError", "read_catalog"]

# The type of the first agent of a run that names none.
ROOT_TYPE = "dispatcher"
# The type of the agent in the console of a project that names none.
COORDINATOR_TYPE = "coordinator"
# The one that answers in a chat.
CHAT_TYPE = "chat-partner"
# The one that writes the directory of a memory by subject. Without it nobody does.
DIRECTORY_TYPE = "directory-writer"

# The workflows that the server alone begins. They name who brings a result together
# with the start of its project, and who makes a request to merge for one.
JOINING_WORKFLOW = "bring-together"
REQUEST_WORKFLOW = "request-to-merge"
_OF_THE_SERVER = frozenset({JOINING_WORKFLOW, REQUEST_WORKFLOW})


class _TypeHead(BaseModel):
    """The fields in the head of a file that describes an agent type."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    model: str
    effort: Effort | None = None
    tools: tuple[Tool, ...] = ()
    spawns: tuple[str, ...] = ()
    workflows: tuple[str, ...] | None = None
    workplace: Place = "none"
    keeps_work: bool = True
    network: bool = False
    remote: bool = False
    checks: str | None = None
    memory: MemoryReach | None = None
    talks_to_person: bool = False
    skills: AllowedSkills = ()


class _CheckHead(BaseModel):
    """The fields in the head of a file that describes a check."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    extends: str | None = None
    allow: tuple[str, ...] = ()
    refuse: tuple[str, ...] = ()
    judge: str
    person: bool


class _WorkflowHead(BaseModel):
    """The fields in the head of a file that describes a workflow."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    lead: str
    reviewer: str | None = None


class _PartHead(BaseModel):
    """The fields in the head of a file that describes a shared part."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    place: int
    when: When


class _SystemHead(BaseModel):
    """The field in the head of the file on the system. It is for whoever reads it."""

    model_config = ConfigDict(extra="forbid")

    description: str


class _CheckOfFile(Check):
    """What the file of a check says by itself."""

    # The check whose rules and whose text come before its own.
    extends: str | None = None


class Catalog:
    """The agent types, the workflows and the checks by their names, and the parts."""

    def __init__(
        self,
        types: Sequence[AgentType],
        workflows: Sequence[Workflow] = (),
        checks: Sequence[Check] = (),
        parts: Sequence[Part] = (),
        skills: Skills | None = None,
        system: str | None = None,
    ) -> None:
        self._types = {one.name: one for one in types}
        self._workflows = {one.name: one for one in workflows}
        self._checks = {one.name: one for one in checks}
        # In the order in which an agent gets them.
        self.parts = sorted(parts, key=lambda one: one.place)
        self.skills = skills or Skills()
        # What every agent is told about the system.
        self.system = system

    @property
    def root(self) -> AgentType:
        return self._types[ROOT_TYPE]

    @property
    def types(self) -> list[AgentType]:
        return list(self._types.values())

    @property
    def workflows(self) -> list[Workflow]:
        return list(self._workflows.values())

    @property
    def checks(self) -> list[Check]:
        return list(self._checks.values())

    def type(self, name: str) -> AgentType | None:
        return self._types.get(name)

    def workflow(self, name: str | None) -> Workflow | None:
        """Return a workflow that an agent may name, or ``None``."""
        if name is None or name in _OF_THE_SERVER:
            return None
        return self._workflows.get(name)

    def workflow_of_server(self, name: str) -> Workflow | None:
        """Return a workflow that the server begins by itself, or ``None``."""
        return self._workflows.get(name)

    def check_of(self, kind: AgentType) -> Check | None:
        """Return what the commands of an agent of a type have to pass."""
        return None if kind.checks is None else self._checks[kind.checks]

    def parts_for(self, kind: AgentType, *, repository: bool) -> str | None:
        """Return the shared parts for an agent of a type, or ``None`` for no part.

        ``repository`` says whether its project has one.
        """
        return text_for(self.parts, kind, repository=repository)

    def types_with(self, part: Part) -> list[str]:
        """Name the types whose agents get a part, in some project at least."""
        return [
            kind.name
            for kind in self._types.values()
            if any(part.when.fits(kind, repository=has) for has in (True, False))
        ]

    def choices(self, names: Sequence[str]) -> tuple[TypeChoice, ...]:
        """Describe types to an agent that chooses one of them."""
        return tuple(
            TypeChoice(
                name=name,
                description=self._types[name].description,
                tools=self._types[name].tools,
                memory=self._types[name].memory,
            )
            for name in names
            if name in self._types
        )

    def workflows_led_by(self, names: Sequence[str]) -> tuple[WorkflowChoice, ...]:
        """Describe the workflows that agents of these types lead.

        One that the server alone begins is not among them.
        """
        return tuple(
            WorkflowChoice(name=one.name, description=one.description, lead=one.lead)
            for one in self._workflows.values()
            if one.lead in names and one.name not in _OF_THE_SERVER
        )

    def workflows_for(self, kind: AgentType) -> tuple[WorkflowChoice, ...]:
        """Describe the workflows that an agent of a type is told of.

        These are all that it can have led, unless its type names some of them. It can
        name each of them when it spawns, also one that it is not told of.
        """
        led = self.workflows_led_by(kind.spawns)
        if kind.workflows is None:
            return led
        by_name = {one.name: one for one in led}
        # The type can be a stored one, and a workflow can be gone by now.
        return tuple(by_name[name] for name in kind.workflows if name in by_name)


def read_catalog(folder: Path) -> Catalog:
    """Read what lies below a folder, or raise ``DescriptionError``."""
    types = _by_name(folder / "agent-types", _type)
    workflows = _by_name(folder / "workflows", _workflow)
    checks = _checks(folder / "checks")
    for file, kind in types.values():
        _refuse_unguarded_tools(file, kind, checks)
        for spawned in kind.spawns:
            _refuse_unknown_type(file, spawned, types)
    for file, workflow in workflows.values():
        _refuse_unknown_type(file, workflow.lead, types)
        if workflow.reviewer is not None:
            _refuse_unknown_type(file, workflow.reviewer, types)
    for name in (ROOT_TYPE, COORDINATOR_TYPE, CHAT_TYPE):
        if name not in types:
            raise DescriptionError(f"There is no agent type {name}.")
    catalog = Catalog(
        [kind for _, kind in types.values()],
        [workflow for _, workflow in workflows.values()],
        [check for _, check in checks.values()],
        _parts(folder / "parts", types),
        read_skills(folder / "skills"),
        _system_text(folder / "system-prompt.md"),
    )
    for file, kind in types.values():
        _refuse_strange_workflows(file, kind, catalog)
    ways = ways_out(catalog.types)
    for file, kind in types.values():
        _refuse_reader_with_way_out(file, kind, ways)
    return catalog


def _checks(folder: Path) -> dict[str, tuple[str, Check]]:
    """Read the checks, each whole. The folder may be missing."""
    if not folder.exists():
        return {}
    found = _by_name(folder, _check)
    return {
        name: (file, _whole(file, one, found)) for name, (file, one) in found.items()
    }


def _whole(
    file: str, one: _CheckOfFile, others: Mapping[str, tuple[str, _CheckOfFile]]
) -> Check:
    """Return a check with what the one that it extends says in front of its own.

    A refusal goes before all that is allowed. So no check takes back what the other one
    refuses.
    """
    fields = dict(one)
    name = fields.pop("extends")
    if name is None:
        return Check(**fields)
    if name not in others:
        raise DescriptionError(f"The file {file} extends the unknown check {name}.")
    _, other = others[name]
    # Who reads a check has two files at most.
    if other.extends is not None:
        raise DescriptionError(
            f"The file {file} extends the check {name}, which extends one itself."
        )
    fields["allow"] = (*other.allow, *one.allow)
    fields["refuse"] = (*other.refuse, *one.refuse)
    fields["instructions"] = f"{other.instructions}\n\n{one.instructions}"
    try:
        return Check(**fields)
    except ValidationError:
        raise DescriptionError(
            f"The file {file} is too long together with the check {name}."
        ) from None


def _system_text(file: Path) -> str | None:
    """Read what every agent is told about the system. The file may be missing."""
    if not file.exists():
        return None
    described = read_file(file)
    try:
        _SystemHead.model_validate(described.head)
    except ValidationError as error:
        raise DescriptionError(_about(described, error)) from None
    if not 0 < len(described.body) <= MAX_TEXT:
        raise DescriptionError(
            f"The file {described.file} has a body that cannot be used: it is empty or"
            f" has more than {MAX_TEXT} characters."
        )
    return described.body


def _parts(folder: Path, types: dict[str, tuple[str, AgentType]]) -> list[Part]:
    """Read what several types share. The folder may be missing."""
    if not folder.exists():
        return []
    parts = _by_name(folder, _part)
    places: dict[int, str] = {}
    for file, part in parts.values():
        for spawned in part.when.spawns:
            _refuse_unknown_type(file, spawned, types)
        if part.place in places:
            raise DescriptionError(
                f"The files {places[part.place]} and {file} have the same place"
                f" {part.place}."
            )
        places[part.place] = file
    found = [part for _, part in parts.values()]
    # An agent can get all of them, and they reach its worker as one text.
    if len("\n\n".join(part.instructions for part in found)) > MAX_TEXT:
        raise DescriptionError(
            f"The files in the folder {folder.name} have more than {MAX_TEXT}"
            " characters together."
        )
    return found


def _by_name(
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


def _refuse_strange_workflows(file: str, kind: AgentType, catalog: Catalog) -> None:
    """Refuse a workflow that no agent of the type can have led."""
    led = {one.name for one in catalog.workflows_led_by(kind.spawns)}
    for name in kind.workflows or ():
        if name not in led:
            raise DescriptionError(
                f"The file {file} names the workflow {name}, which an agent of this"
                " type cannot have led."
            )


def _refuse_reader_with_way_out(
    file: str, kind: AgentType, ways: Mapping[str, str]
) -> None:
    """Refuse a tool that reads from outside where something could be carried out."""
    reading = [tool for tool in kind.tools if tool in OUTSIDE_TOOLS]
    if reading and kind.name in ways:
        raise DescriptionError(
            f"The file {file} names the tool {reading[0]}, and the type {kind.name}"
            f" {ways[kind.name]}. Who reads from outside must have no way to a network."
        )


def _refuse_unguarded_tools(file: str, kind: AgentType, checks: Container[str]) -> None:
    """Refuse a tool that changes something without what it needs."""
    changing = [tool for tool in kind.tools if tool in CHANGING_TOOLS]
    if changing and kind.workplace == "none":
        raise DescriptionError(
            f"The file {file} names the tool {changing[0]} and no workplace."
        )
    remembering = [tool for tool in kind.tools if tool in MEMORY_TOOLS]
    if remembering and kind.memory == "none":
        raise DescriptionError(
            f"The file {file} names the tool {remembering[0]} and no memory."
        )
    if kind.remote and "run_command" not in changing:
        raise DescriptionError(
            f"The file {file} names the remote and no tool run_command."
        )
    if kind.remote and not kind.network:
        raise DescriptionError(f"The file {file} names the remote and no network.")
    if "run_command" in changing and kind.checks is None:
        raise DescriptionError(
            f"The file {file} names the tool run_command and no check."
        )
    if kind.checks is not None and kind.checks not in checks:
        raise DescriptionError(
            f"The file {file} names the unknown check {kind.checks}."
        )


def _type(described: Description) -> AgentType:
    head = _TypeHead.model_validate(described.head)
    # What an agent read could leave the system with its next question or command.
    outside = any(tool in OUTSIDE_TOOLS for tool in head.tools) or head.network
    memory = head.memory or ("own" if outside else "all")
    fields: dict[str, Any] = dict(head) | {"memory": memory}
    return AgentType(**fields, instructions=described.body)


def _workflow(described: Description) -> Workflow:
    head = _WorkflowHead.model_validate(described.head)
    return Workflow(**dict(head), instructions=described.body)


def _check(described: Description) -> _CheckOfFile:
    head = _CheckHead.model_validate(described.head)
    return _CheckOfFile(**dict(head), instructions=described.body)


def _part(described: Description) -> Part:
    head = _PartHead.model_validate(described.head)
    return Part(**dict(head), instructions=described.body)


def _about(described: Description, error: ValidationError) -> str:
    """Name the first field that is wrong and why."""
    first = error.errors(include_input=False, include_url=False)[0]
    field = first["loc"][0] if first["loc"] else "head"
    if field == "when" and len(first["loc"]) > 1:
        field = f"when.{first['loc'][1]}"
    if field == "working_copy":
        return (
            f"The file {described.file} has the field working_copy. Its name is"
            " workplace now."
        )
    if field == "instructions":
        return (
            f"The file {described.file} has a body that cannot be used: it is empty"
            " or too long."
        )
    return f"The field {field} of the file {described.file} is wrong: {first['msg']}."

"""The agent types, the checks and the workflows that the server knows.

They are read once, at the start of the server. A file that is wrong stops
the start. A skill that is wrong does not.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from benethos_officina_common.descriptions.agent_types import (
    CHANGING_TOOLS,
    CONSOLE_TOOLS,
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
from benethos_officina_server.domain.skills import Skills, read_skills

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


class _SystemHead(BaseModel):
    """The field in the head of the file on the system. It is for whoever reads it."""

    model_config = ConfigDict(extra="forbid")

    description: str


# The tools that a coordinator alone has. Every agent that leads a later run of a thread
# gets `read_run`. A coordinator that folds has `write_note` and none of the others.
_OF_A_COORDINATOR = CONSOLE_TOOLS - {"read_run"} | {"write_note"}


class MemoryTexts(BaseModel):
    """What an agent is told about the memory. Each part goes to the types that it fits.

    The first three are the fields in the head of the file, and the last is its body.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    reads: str = ""
    marks: str = ""
    spawns: str = ""
    every: str = ""

    def of(self, kind: AgentType) -> str | None:
        """Return the text for a type, or ``None`` for one without a memory."""
        fitting = [("search_memory", self.reads)]
        # A coordinator marks and decides for the whole project. Its own file says how.
        if not _OF_A_COORDINATOR & set(kind.tools):
            fitting += [("mark_point", self.marks), ("take_in_point", self.spawns)]
        parts = [
            text.strip()
            for tool, text in fitting
            if tool in kind.tools and text.strip()
        ]
        if kind.memory == "none" or not parts:
            return None
        return "\n\n".join([self.every.strip(), *parts]).strip()


class Catalog:
    """The agent types, the workflows and the checks by their names."""

    def __init__(
        self,
        types: Sequence[AgentType],
        workflows: Sequence[Workflow] = (),
        checks: Sequence[Check] = (),
        memory: MemoryTexts | None = None,
        skills: Skills | None = None,
        system: str | None = None,
    ) -> None:
        self._types = {one.name: one for one in types}
        self._workflows = {one.name: one for one in workflows}
        self._checks = {one.name: one for one in checks}
        self._memory = memory or MemoryTexts()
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

    def memory_text(self, kind: AgentType) -> str | None:
        """Return what an agent of a type is told about the memory."""
        return self._memory.of(kind)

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


def read_catalog(folder: Path) -> Catalog:
    """Read what lies below a folder, or raise ``DescriptionError``."""
    types = _by_name(folder / "agent-types", _type)
    workflows = _by_name(folder / "workflows", _workflow)
    checks = {}
    if (folder / "checks").exists():
        checks = _by_name(folder / "checks", _check)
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
    return Catalog(
        [kind for _, kind in types.values()],
        [workflow for _, workflow in workflows.values()],
        [check for _, check in checks.values()],
        _memory_texts(folder / "memory.md", [kind for _, kind in types.values()]),
        read_skills(folder / "skills"),
        _system_text(folder / "system-prompt.md"),
    )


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


def _memory_texts(file: Path, types: Sequence[AgentType]) -> MemoryTexts:
    """Read what agents are told about the memory. The file may be missing."""
    if not file.exists():
        return MemoryTexts()
    described = read_file(file)
    try:
        # The body has no name in the head.
        texts = MemoryTexts.model_validate(described.head | {"every": described.body})
    except ValidationError as error:
        raise DescriptionError(_about(described, error)) from None
    longest = max((len(texts.of(kind) or "") for kind in types), default=0)
    if longest > MAX_TEXT:
        raise DescriptionError(
            f"The file {described.file} has more than {MAX_TEXT} characters for one"
            " type."
        )
    return texts


def _by_name[Described: AgentType | Workflow | Check](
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


def _check(described: Description) -> Check:
    head = _CheckHead.model_validate(described.head)
    return Check(**dict(head), instructions=described.body)


def _about(described: Description, error: ValidationError) -> str:
    """Name the first field that is wrong and why."""
    first = error.errors(include_input=False, include_url=False)[0]
    field = first["loc"][0] if first["loc"] else "head"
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

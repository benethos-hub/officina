"""Count what an agent of each type of the example gets before it has done anything.

The server and the worker put the texts and the tools together, as in a run. A stand-in
for the model counts them, so no request leaves the machine. Run it before and after a
change to the texts, from the root of the repository:

    uv run python tests/size_of_types.py
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import astuple, dataclass, fields
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition

from benethos_officina_common.messaging.chats import Talk
from benethos_officina_common.messaging.console import ConsoleBriefing, Mode
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    RequestToMerge,
)
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_server.domain.catalog import (
    CHAT_TYPE,
    COORDINATOR_TYPE,
    DIRECTORY_TYPE,
    JOINING_WORKFLOW,
    REQUEST_WORKFLOW,
    Catalog,
    read_catalog,
)
from benethos_officina_server.domain.copies import fitted
from benethos_officina_server.domain.runs.first_agents import (
    chat_partner,
    coordinator_of,
)
from benethos_officina_server.domain.skills import in_a_list
from benethos_officina_server.shared.memory import KINDS_IN_USE
from benethos_officina_server.shared.projects import Project
from benethos_officina_server.shared.users import Named
from benethos_officina_worker.turns.agent import build_agent
from given_messages import given

CONFIG = Path(__file__).resolve().parent.parent / "config"
# With a repository, without a remote and with nothing else that an agent is told of.
_PROJECT: Final = Project(
    id=uuid4(),
    owner_id=(_OWNER := uuid4()),
    owner=Named(_OWNER, "Pat"),
    name="parking",
    repository="parking",
    has_credential=False,
    created_at=datetime.now(UTC),
    archived_at=None,
)
_REQUEST: Final = RequestToMerge(
    git_server=GitServer.FORGEJO,
    commit="0a" * 20,
    target="main",
    branch="officina/parking",
    title="Count the cars",
)


@dataclass(frozen=True)
class Size:
    """How many characters an agent of a type gets, by where they come from."""

    type: str
    # The text on the system, that of the type and what it shares with others.
    system: int
    own: int
    parts: int
    # What the worker adds: the workplace, the skills, the types and the workflows.
    worker: int
    tools: int
    all: int


class _CountedError(Exception):
    """The model was asked, and what it got is known."""


def _briefing(catalog: Catalog, name: str) -> Briefing:
    """Return what the server tells a new agent of a type, without a task."""
    more: dict[str, Any] = {"project_id": _PROJECT.id, "console": None}
    if name == COORDINATOR_TYPE:
        kind = coordinator_of(catalog, _PROJECT)
        more["console"] = given(
            ConsoleBriefing,
            place=2,
            conversation=None,
            folds=False,
            summary_size=1_000,
            notices=None,
            overview="There is no thread.",
            papers=(),
            results=Mode.AUTO,
            questions=Mode.AUTO,
        )
    elif name == CHAT_TYPE:
        kind = chat_partner(catalog)
        more |= {"project_id": None, "talk": given(Talk)}
    else:
        [kind] = [fitted(one, _PROJECT) for one in catalog.types if one.name == name]
        more["ends"] = _end_of(catalog, name)
        if more["ends"] == "request_to_merge":
            more["request_to_merge"] = _REQUEST
    return given(
        Briefing,
        turn=1,
        went_on=None,
        type=kind,
        system=catalog.system,
        parts=catalog.parts_for(kind, repository=True),
        point_kinds=KINDS_IN_USE if "mark_point" in kind.tools else (),
        task="Look.",
        instructions=None,
        record=None,
        thread_branch=None,
        lacks_repository=False,
        messages=(),
        last_step=0,
        last_seq=0,
        confirm_within=30,
        max_requests=50,
        spawns=catalog.choices(kind.spawns),
        skills=in_a_list(catalog.skills.for_type(kind, "all")),
        workflows=catalog.workflows_for(kind),
        workflow=None,
        check=catalog.check_of(kind),
        results=None,
        **more,
    )


def _end_of(catalog: Catalog, name: str) -> str | None:
    """Return how a run ends that the server alone begins with an agent of a type."""
    joining = catalog.workflow_of_server(JOINING_WORKFLOW)
    asking = catalog.workflow_of_server(REQUEST_WORKFLOW)
    ends = {DIRECTORY_TYPE: "directory"}
    if joining is not None:
        ends |= {joining.lead: "joining", str(joining.reviewer): "check"}
    if asking is not None:
        ends[asking.lead] = "request_to_merge"
    return ends.get(name)


async def _asked(briefing: Briefing) -> AgentInfo:
    """Return what a model gets with the first request of an agent."""
    seen: list[AgentInfo] = []

    def count(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(info)
        raise _CountedError

    agent = build_agent(
        briefing, FunctionModel(count), work_counts=briefing.type.keeps_work
    )
    # No tool is called, so none needs its surroundings.
    nothing: Any = None
    with suppress(_CountedError):
        await agent.run(briefing.task, deps=nothing)
    [info] = seen
    return info


def _length(tool: ToolDefinition) -> int:
    """Return how long a tool is as a model gets it."""
    sent = {
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.parameters_json_schema,
    }
    return len(json.dumps(sent, ensure_ascii=False, separators=(",", ":")))


def size_of(catalog: Catalog, name: str) -> Size:
    """Count what an agent of a type gets in a project with a repository."""
    briefing = _briefing(catalog, name)
    info = asyncio.run(_asked(briefing))
    text = info.instructions or ""
    files = (briefing.system or "", briefing.type.instructions, briefing.parts or "")
    for one in files:
        if one not in text:
            raise ValueError(f"The agent {name} does not get a text of the files.")
    system, own, parts = map(len, files)
    tools = sum(map(_length, (*info.function_tools, *info.output_tools)))
    return Size(
        type=name,
        system=system,
        own=own,
        parts=parts,
        worker=len(text) - system - own - parts,
        tools=tools,
        all=len(text) + tools,
    )


def _table(sizes: list[Size]) -> Iterator[str]:
    """Write the sizes in columns, with the largest first."""
    yield " ".join(
        [f"{'type':<22}", *(f"{one.name:>7}" for one in fields(Size)[1:])],
    )
    for size in sorted(sizes, key=lambda one: -one.all):
        name, *numbers = astuple(size)
        yield " ".join([f"{name:<22}", *(f"{one:>7}" for one in numbers)])


def main() -> None:
    """Print how many characters an agent of each type gets."""
    # Pydantic AI shows a banner at the first run, and asks its maker for its newest
    # version then. The presence of a variable turns each off.
    for variable in ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER"):
        os.environ.setdefault(variable, "1")
    catalog = read_catalog(CONFIG)
    for line in _table([size_of(catalog, one.name) for one in catalog.types]):
        print(line)


if __name__ == "__main__":
    main()

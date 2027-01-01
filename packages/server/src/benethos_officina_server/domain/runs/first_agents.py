"""Store a run with its first agent."""

from __future__ import annotations

from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.descriptions.agent_types import (
    CHANGING_TOOLS,
    FILE_TOOLS,
    OUTSIDE_TOOLS,
    AgentType,
    Tool,
)
from benethos_officina_common.states import AgentState, RunState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import (
    CHAT_TYPE,
    COORDINATOR_TYPE,
    DIRECTORY_TYPE,
    Catalog,
)
from benethos_officina_server.domain.copies import fitted, has_repository, workplace_for
from benethos_officina_server.shared.projects import NewProject, Project
from benethos_officina_server.shared.runs import NewAgent, NewRun


class UnknownTypeError(Exception):
    """There is no agent type with this name."""


class NotForAThreadError(Exception):
    """An agent type has a place of its own and does not work in a thread."""


# One answers in a chat, and the other one writes the directory of a memory. In a thread
# they would miss what the server gives them there.
_NOT_FOR_A_THREAD: Final = frozenset({CHAT_TYPE, DIRECTORY_TYPE})


def first_type(
    catalog: Catalog, name: str | None, project: Project | None = None
) -> AgentType:
    """Return the type of the first agent of a run in a thread.

    Without a name it is the type for that. Raise ``UnknownTypeError`` when there
    is no such type, and ``NotForAThreadError`` when its agents work elsewhere.
    """
    if name in _NOT_FOR_A_THREAD:
        raise NotForAThreadError(name)
    root_type = catalog.root if name is None else catalog.type(name)
    if root_type is None:
        raise UnknownTypeError(str(name))
    return fitted(root_type, project)


def coordinator_of(catalog: Catalog, project: NewProject) -> AgentType:
    """Return the type of the agent that works in the console of a project.

    The project can name the type and the model. The agent works alone and has no
    workplace, whatever its type says, and it reads nothing from outside. It reads files
    when the project names papers in a repository. Raise ``UnknownTypeError`` when there
    is no such type.
    """
    name = project.coordinator or COORDINATOR_TYPE
    kind = catalog.type(name)
    if kind is None:
        raise UnknownTypeError(name)
    reads = project.repository is not None and bool(project.papers)
    without = OUTSIDE_TOOLS | (CHANGING_TOOLS if reads else FILE_TOOLS)
    return kind.model_copy(
        update={
            "model": project.coordinator_model or kind.model,
            "tools": tuple(tool for tool in kind.tools if tool not in without),
            "spawns": (),
            "workplace": "none",
            "network": False,
            "remote": False,
            "checks": None,
        }
    )


def reads_earlier_runs(kind: AgentType) -> AgentType:
    """Return a type with the tool that reads an earlier run of the same thread."""
    if "read_run" in kind.tools:
        return kind
    return kind.model_copy(update={"tools": (*kind.tools, "read_run")})


# What the agent of a chat can use of the tools that its type names. It changes nothing.
_FOR_A_CHAT: Final[frozenset[Tool]] = frozenset(
    {"search_web", "read_page", "read_project_file"}
)


def chat_partner(catalog: Catalog) -> AgentType:
    """Return the type of the agent that answers in a chat.

    It works alone and has no workplace, no skills and no memory, whatever its type
    says. Raise ``UnknownTypeError`` when there is no such type.
    """
    kind = catalog.type(CHAT_TYPE)
    if kind is None:
        raise UnknownTypeError(CHAT_TYPE)
    return kind.model_copy(
        update={
            "tools": tuple(tool for tool in kind.tools if tool in _FOR_A_CHAT),
            "spawns": (),
            "workplace": "none",
            "network": False,
            "remote": False,
            "checks": None,
            "skills": (),
            "memory": "none",
        }
    )


def first_agent(
    catalog: Catalog,
    run_id: UUID,
    task: str,
    root_type: AgentType,
    project: Project | None = None,
) -> NewAgent:
    """Return the first agent of a new run.

    Raise ``NoWorkplaceAboveError`` when agents of its type work in the workplace of a
    parent.
    """
    agent_id = uuid4()
    return NewAgent(
        id=agent_id,
        run_id=run_id,
        parent_id=None,
        type=root_type,
        workflow=None,
        check=catalog.check_of(root_type),
        workplace=workplace_for(
            root_type, agent_id, None, has_copy=has_repository(project)
        ),
        task=task,
    )


async def add_run(data: Transaction, run: NewRun, root: NewAgent) -> None:
    """Store a run with its first agent. One that does not wait gets a worker."""
    await data.runs.add(run)
    await data.agents.add(root, AgentState.READY)
    if run.state != RunState.WAITING:
        await data.tasks.add(uuid4(), root.id, "turn")

"""The console of a project: the thread in which its coordinator works."""

from __future__ import annotations

from uuid import UUID, uuid4

from agent_xt_common.descriptions.agent_types import REPOSITORY_TOOLS, AgentType
from agent_xt_common.states import Author, ThreadKind
from agent_xt_server.domain.catalog import COORDINATOR_TYPE, Catalog
from agent_xt_server.domain.runs.runs import UnknownTypeError
from agent_xt_server.shared.records import NewThread, Project


def new_console(project_id: UUID) -> NewThread:
    """Return the console of a new project."""
    return NewThread(
        id=uuid4(),
        project_id=project_id,
        title="Console",
        short="console",
        kind=ThreadKind.CONSOLE,
        opened_by=Author.SERVER,
    )


def coordinator_of(catalog: Catalog, project: Project) -> AgentType:
    """Return the type of the agent that works in the console of a project.

    The project can name the type and the model. The agent works alone and has no
    working copy, whatever its type says. Raise ``UnknownTypeError`` when there is
    no such type.
    """
    name = project.coordinator or COORDINATOR_TYPE
    kind = catalog.type(name)
    if kind is None:
        raise UnknownTypeError(name)
    return kind.model_copy(
        update={
            "model": project.coordinator_model or kind.model,
            "tools": tuple(tool for tool in kind.tools if tool not in REPOSITORY_TOOLS),
            "spawns": (),
            "working_copy": "none",
            "network": False,
            "checks": None,
        }
    )

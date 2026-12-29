"""What an agent works on: a working copy, a folder that it reads, or nothing."""

from __future__ import annotations

from uuid import UUID

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.messaging.turns import WorkingCopy
from agent_xt_server.shared.records import Agent, Project


class NoCopyAboveError(Exception):
    """An agent is to work in the copy of its parent, and there is none."""


def fitted(kind: AgentType, project: Project | None) -> AgentType:
    """Return a type as an agent of a project gets it.

    Without a repository there is no file to read or to change. Every tool that a
    type can name works on files.
    """
    if project is None or project.repository is not None:
        return kind
    return kind.model_copy(
        update={"tools": (), "working_copy": "none", "network": False, "checks": None}
    )


def copy_for(
    kind: AgentType, agent_id: UUID, parent: Agent | None
) -> WorkingCopy | None:
    """Return the working copy of a new agent, or ``None`` when it gets none.

    A copy of its own comes from the one of the parent, when that has one.
    Raise ``NoCopyAboveError``.
    """
    above = None if parent is None else parent.working_copy
    origin = None if above is None else above.owner
    match kind.working_copy:
        case "none":
            return None
        case "own":
            return WorkingCopy(owner=agent_id, origin=origin)
        case "parent":
            if above is None:
                raise NoCopyAboveError(kind.name)
            return above

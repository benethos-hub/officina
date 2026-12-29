"""Which working copy an agent works in."""

from __future__ import annotations

from uuid import UUID

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.messaging.turns import WorkingCopy
from agent_xt_server.shared.records import Agent


class NoCopyAboveError(Exception):
    """An agent is to work in the copy of its parent, and there is none."""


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

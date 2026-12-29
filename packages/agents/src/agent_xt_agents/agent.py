"""Build an agent from its type."""

from __future__ import annotations

from pydantic_ai import Agent, DeferredToolRequests
from pydantic_ai.models import Model

from agent_xt_agents.tools.surroundings import Surroundings
from agent_xt_agents.tools.table import tools_for
from agent_xt_common.descriptions.agent_types import CHANGING_TOOLS
from agent_xt_common.messaging.turns import Briefing

# An agent ends a turn with its result or with calls that wait.
Output = str | DeferredToolRequests
RunnableAgent = Agent[Surroundings, Output]


def build_agent(briefing: Briefing, model: Model) -> RunnableAgent:
    """Build an agent of the type that a briefing names."""
    kind = briefing.type
    agent = Agent(
        model,
        name=kind.name,
        deps_type=Surroundings,
        output_type=[str, DeferredToolRequests],
        instructions=_instructions(briefing),
    )
    for tool in tools_for(briefing):
        # Two calls of one answer must not change a file at the same time.
        agent.tool(sequential=tool.__name__ in CHANGING_TOOLS)(tool)
    return agent


def _instructions(briefing: Briefing) -> str:
    parts = [briefing.type.instructions]
    if briefing.workflow is not None:
        parts.append(f"Work in this way:\n\n{briefing.workflow.instructions}")
    if briefing.spawns:
        types = [f"- {one.name}: {one.description}" for one in briefing.spawns]
        parts.append("\n".join(["You can spawn agents of these types:", *types]))
    if briefing.workflows:
        workflows = [
            f"- {one.name}, led by {one.lead}: {one.description}"
            for one in briefing.workflows
        ]
        parts.append("\n".join(["You can choose these workflows:", *workflows]))
    return "\n\n".join(parts)

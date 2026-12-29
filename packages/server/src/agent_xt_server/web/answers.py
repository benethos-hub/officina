"""Turn what is stored into what the API sends."""

from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from agent_xt_common import api
from agent_xt_server.domain.projects import projects, threads
from agent_xt_server.domain.runs import reading


def project_sent(project: projects.Project) -> api.Project:
    return api.Project(**asdict(project))


def run_sent(run: reading.Run) -> api.Run:
    return api.Run(**asdict(run))


def thread_sent(thread: threads.Thread) -> api.Thread:
    return api.Thread(**asdict(thread))


def agent_sent(agent: reading.Agent) -> api.Agent:
    return api.Agent(
        id=agent.id,
        parent_id=agent.parent_id,
        type=agent.type.name,
        model=agent.type.model,
        task=agent.task,
        state=agent.state,
        turn=agent.turn,
        input_tokens=agent.input_tokens,
        output_tokens=agent.output_tokens,
        question=agent.question,
        commands=[
            api.WaitingCommand(
                step=one.step,
                call_id=one.call_id,
                command=one.command or "",
                reason=one.reason or "",
            )
            for one in agent.commands
        ],
        working_copy=_working_copy(agent),
        branch=agent.branch,
        created_at=agent.created_at,
    )


def _working_copy(agent: reading.Agent) -> Literal["own", "shared"] | None:
    if agent.working_copy is None:
        return None
    return "own" if agent.working_copy.owner == agent.id else "shared"


def event_sent(stored: reading.StoredEvent) -> api.Event:
    return api.Event.model_validate(
        {**stored.event.model_dump(), "position": stored.position}
    )

"""When an agent goes on whose provider is away."""

from __future__ import annotations

import secrets
from dataclasses import replace
from datetime import datetime, timedelta

from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFailedData,
    AgentPaused,
    Event,
)
from benethos_officina_common.states import AgentState
from benethos_officina_server.shared.records import Agent

# How long each of the first pauses lasts. Every later one lasts ``_LONGEST``.
_FIRST = (timedelta(minutes=10), timedelta(minutes=20), timedelta(minutes=40))
_LONGEST = timedelta(hours=1)
# At most so many seconds come on top, by chance. Not all agents come back at once then.
_SPREAD = 60
# How long a worker repeats a request after a pause, in seconds. A provider that is
# still away would hold it for longer each time.
_REPEAT_WITHIN = 60.0


def paused(agent: Agent, now: datetime) -> Agent:
    """Return an agent whose turn has ended as it is while its provider is away."""
    since = agent.paused_since or now
    spread = timedelta(seconds=secrets.randbelow(_SPREAD + 1))
    return replace(
        agent,
        state=AgentState.PAUSED,
        went_on="provider_away",
        paused_since=since,
        goes_on_at=now + _pause_after(now - since) + spread,
    )


def repeat_within(agent: Agent) -> float | None:
    """Return how long a request is repeated, or nothing for the time of the worker."""
    return None if agent.paused_since is None else _REPEAT_WITHIN


def _pause_after(away: timedelta) -> timedelta:
    """Return how long the next pause lasts when a provider was away so long."""
    ends = timedelta(0)
    for pause in _FIRST:
        ends += pause
        if away < ends:
            return pause
    return _LONGEST


def or_failure(agent: Agent, event: Event, at_most: timedelta, now: datetime) -> Event:
    """Return a failure in the place of a pause when the provider was away too long.

    It keeps the id and the number of the event, so it counts as the same one.
    """
    if not isinstance(event, AgentPaused):
        return event
    if now - (agent.paused_since or now) < at_most:
        return event
    fields = {name: getattr(event, name) for name in type(event).model_fields}
    data = AgentFailedData(error=event.data.error, message=event.data.message)
    return AgentFailed.model_validate(fields | {"kind": "agent_failed", "data": data})

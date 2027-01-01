"""How long an agent is paused, and when its pause becomes a failure."""

from __future__ import annotations

import secrets
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Final

from benethos_officina_common.messaging.event_data import AgentFailedData
from benethos_officina_common.messaging.events import AgentFailed, AgentPaused, Event
from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.states import AgentState
from benethos_officina_server.shared.runs import Agent

# How long each of the first pauses lasts. Every later one lasts ``_LONGEST``.
_FIRST = (timedelta(minutes=10), timedelta(minutes=20), timedelta(minutes=40))
_LONGEST = timedelta(hours=1)
# At most so many seconds come on top, by chance. Not all agents come back at once then.
_SPREAD = 60
# How long a worker repeats a request after a pause, in seconds. A provider that is
# still away would hold it for longer each time.
_REPEAT_WITHIN = 60.0
# Why an agent is paused, as a part of a sentence.
WHY_PAUSED: Final[dict[PauseReason, str]] = {
    "provider_away": "the provider of its model is away",
    "money": "the money for its model is used up",
    "key": "the key for its model is refused",
    "model": "its model is not known where the system asks for it, or the key may not"
    " use it",
}


def paused(agent: Agent, reason: PauseReason, now: datetime) -> Agent:
    """Return an agent whose turn has ended as it is in its pause.

    It goes on by itself when its provider can be back. Else it waits for a person.
    """
    since = _since(agent, reason) or now
    goes_on_at = None
    if reason == "provider_away":
        spread = timedelta(seconds=secrets.randbelow(_SPREAD + 1))
        goes_on_at = now + _pause_after(now - since) + spread
    return replace(
        agent,
        state=AgentState.PAUSED,
        went_on="pause_over",
        pause_reason=reason,
        paused_since=since,
        goes_on_at=goes_on_at,
    )


def _since(agent: Agent, reason: PauseReason) -> datetime | None:
    """Return since when an agent has had no answer for this reason, if it has one.

    The time of another reason does not count. An agent can wait for days for money and
    find its provider away after that.
    """
    return agent.paused_since if agent.pause_reason == reason else None


def repeat_within(agent: Agent) -> float | None:
    """Return how long a request is repeated after a provider was away.

    Without a value the time of the worker counts.
    """
    return _REPEAT_WITHIN if agent.pause_reason == "provider_away" else None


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
    if not isinstance(event, AgentPaused) or event.data.reason != "provider_away":
        return event
    if now - (_since(agent, "provider_away") or now) < at_most:
        return event
    fields = {name: getattr(event, name) for name in type(event).model_fields}
    data = AgentFailedData(error=event.data.error, message=event.data.message)
    return AgentFailed.model_validate(fields | {"kind": "agent_failed", "data": data})

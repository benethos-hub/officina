"""The states of an agent that gets no further turn."""

from __future__ import annotations

from benethos_officina_common.states import AgentState

ENDED = (AgentState.FINISHED, AgentState.FAILED, AgentState.STOPPED)

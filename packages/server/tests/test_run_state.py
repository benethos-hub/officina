"""The state of a run follows from the kinds of its events."""

from __future__ import annotations

import pytest

from agent_xt_server.domain.runs import RunState, state_after


@pytest.mark.parametrize(
    ("kind", "state"),
    [
        ("agent_started", RunState.RUNNING),
        ("agent_finished", RunState.FINISHED),
        ("agent_failed", RunState.FAILED),
        ("tool_called", RunState.OPENED),
    ],
)
def test_the_state_follows_the_kind(kind: str, state: RunState) -> None:
    assert state_after(RunState.OPENED, kind) == state

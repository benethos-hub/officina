"""The states of a run and of an agent."""

from __future__ import annotations

from enum import StrEnum


class RunState(StrEnum):
    OPENED = "opened"
    RUNNING = "running"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"


class AgentState(StrEnum):
    # A task for its next turn lies ready for a worker.
    READY = "ready"
    WORKING = "working"
    WAITING = "waiting"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"

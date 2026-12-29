"""The states of a run and of an agent."""

from __future__ import annotations

from enum import StrEnum


class RunState(StrEnum):
    # It is entered in a thread and has not begun.
    WAITING = "waiting"
    OPENED = "opened"
    RUNNING = "running"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"


class ThreadState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class AgentState(StrEnum):
    # A task for its next turn lies ready for a worker.
    READY = "ready"
    WORKING = "working"
    WAITING = "waiting"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"

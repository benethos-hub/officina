"""The states of a run, a thread and an agent, and who began what."""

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


class ThreadKind(StrEnum):
    WORK = "work"
    # The thread in which the coordinator of a project works. A project has one.
    CONSOLE = "console"


class HeldFor(StrEnum):
    """Why the runs of a line wait until somebody lets it go on."""

    # A run failed or was stopped.
    FAILURE = "failure"
    # Too many runs of a console began without a text of a person.
    NOTICES = "notices"


class Author(StrEnum):
    """Who opened a thread or entered a run."""

    PERSON = "person"
    COORDINATOR = "coordinator"
    # It enters a run into a console when a thread came to rest or asks something.
    SERVER = "server"


class NoticeReason(StrEnum):
    """Why the server tells the console about a thread."""

    # Its last run ended in this state, and no other one begins by itself.
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"
    # The first agent of its run has a question.
    ASKS = "asks"


class AgentState(StrEnum):
    # A task for its next turn lies ready for a worker.
    READY = "ready"
    WORKING = "working"
    WAITING = "waiting"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"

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


class FilePlace(StrEnum):
    """Where the files of a project lie."""

    # The server keeps them and hands them out.
    SERVER = "server"
    # They lie in a folder that the workers were started with. The server has only the
    # list of what agents saved there.
    DISK = "disk"


class ProjectFilter(StrEnum):
    """Which projects a list holds. One can need a person and work at once."""

    # A question or a command of one of its runs waits for a person.
    NEEDS_PERSON = "needs_person"
    # One of its runs is at work.
    WORKING = "working"
    # Neither of the two.
    AT_REST = "at_rest"
    # It is in the archive. The other filters leave such projects out.
    ARCHIVED = "archived"


class ThreadFilter(StrEnum):
    """Which threads a list holds. A thread can fit more than one of them."""

    OPEN = "open"
    CLOSED = "closed"
    # One of its runs is at work. A closed thread can still have one.
    WORKING = "working"
    # A question or a command of one of its runs waits for a person.
    WAITING = "waiting"


class ThreadStanding(StrEnum):
    """How a thread stands. When several fit, the first of these holds."""

    # A question or a command waits for a person.
    ASKS = "asks"
    # The runs in its line wait until somebody lets them go on.
    HELD = "held"
    WORKING = "working"
    CLOSED = "closed"
    # None of its runs has begun.
    NEW = "new"
    # The rest say how the last run that began came to its end.
    FAILED = "failed"
    STOPPED = "stopped"
    FINISHED = "finished"


class ResultState(StrEnum):
    """What became of the result of a closed thread.

    The threads of a project start at a branch. A confirmed result is brought into it.
    """

    # Nobody confirmed the result, or the project does not move that branch.
    NOT_ASKED = "not_asked"
    # A worker is to do it.
    WAITING = "waiting"
    # The branch went forward to it.
    BROUGHT_IN = "brought_in"
    # The branch holds something that the result does not, so it cannot go forward.
    BESIDE = "beside"
    # The branch is checked out where a person works, or files there are changed.
    IN_USE = "in_use"
    # The thread left no commit.
    NOTHING = "nothing"
    # No worker could do it.
    FAILED = "failed"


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

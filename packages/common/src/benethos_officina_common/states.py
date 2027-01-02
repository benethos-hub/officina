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
    # It left work that is not in the branch that new threads start from, and nobody is
    # bringing it in. A project that does not move this branch has none.
    OUTSIDE = "outside"


class FileOrder(StrEnum):
    """In which order a list holds files."""

    # What was saved last comes first.
    NEWEST = "newest"
    # Upper and lower case are the same.
    NAME = "name"


class ThreadStanding(StrEnum):
    """How a thread stands. When several fit, the first of these holds."""

    # A question, a command or a pause waits for a person.
    ASKS = "asks"
    # The coordinator checked its result, and a person confirms it.
    TO_CONFIRM = "to_confirm"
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
    """What became of the confirmed result of a thread.

    The threads of a project start at a branch. A confirmed result is brought into it.
    When the project names its Git server, a request to merge is made there instead.
    """

    # Nobody confirmed the result, or the project does neither of the two.
    NOT_ASKED = "not_asked"
    # A worker is to do it.
    WAITING = "waiting"
    # An agent brings it together with that branch, or a second one checks that.
    JOINING = "joining"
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
    # An agent writes the text of the request to merge, and a worker pushes the result.
    REQUESTING = "requesting"
    # The request was made. What became of it there is not known here.
    REQUESTED = "requested"
    # The branch was pushed. A person makes the request.
    PUSHED = "pushed"
    # Neither of the two could be done.
    NOT_REQUESTED = "not_requested"


class ResultReason(StrEnum):
    """Why a result stays beside its branch, or why there is no request to merge."""

    # There is no type of agent for it.
    NO_AGENT = "no_agent"
    # The agent failed or was stopped, or it ended without saying how it went.
    NOT_FINISHED = "not_finished"
    # The agent could not bring both together.
    GAVE_UP = "gave_up"
    TESTS_FAILED = "tests_failed"
    # What the agent left does not hold the work of the thread.
    WORK_MISSING = "work_missing"
    # The second agent found something wrong, or could not say.
    REFUSED = "refused"
    UNSURE = "unsure"
    # The branch moved again and again while the agents worked.
    MOVED_AGAIN = "moved_again"
    # These six are for a request to merge. The Git server shows none for the result.
    NO_REQUEST = "no_request"
    # The branch there is not at the commit of the result.
    NOT_PUSHED = "not_pushed"
    # The Git server did not answer.
    REMOTE_SILENT = "remote_silent"
    # There was a request for the commit already, and the run made none.
    MADE_BEFORE = "made_before"
    # The branch to merge into has a name that no command is to hold.
    TARGET_REFUSED = "target_refused"
    # Somebody confirmed the result before the project had its remote or its product.
    CONFIRMED_BEFORE = "confirmed_before"


class RunPurpose(StrEnum):
    """What a run is for that the server enters by itself."""

    # Two that bring the result of a thread in.
    JOINING = "joining"
    CHECK = "check"
    # It writes the directory of the memory by subject.
    DIRECTORY = "directory"
    # It makes a request to merge at the Git server of the project.
    REQUEST_TO_MERGE = "request_to_merge"


class ChatAge(StrEnum):
    """The filters for a list of chats, by the time of the newest text of a person."""

    TODAY = "today"
    # The last seven days, today included.
    WEEK = "week"
    OLDER = "older"


class Whose(StrEnum):
    """Whose chats a list holds."""

    OWN = "own"
    # Those of others, to which the one who asks has access.
    SHARED = "shared"


class ThreadKind(StrEnum):
    WORK = "work"
    # The thread in which the coordinator of a project works. A project has one.
    CONSOLE = "console"
    # A talk of a person with one agent. It belongs to no project.
    CHAT = "chat"
    # The thread in which the server lets agents keep a project in order. No list of
    # threads shows it.
    UPKEEP = "upkeep"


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


class ProjectAct(StrEnum):
    """What a person did with a project itself."""

    ENTERED = "entered"
    # Fields of the project have other values.
    CHANGED = "changed"
    ARCHIVED = "archived"
    TAKEN_BACK = "taken_back"
    LINK_ADDED = "link_added"
    LINK_CHANGED = "link_changed"
    LINK_REMOVED = "link_removed"
    CREDENTIAL_SET = "credential_set"
    CREDENTIAL_REMOVED = "credential_removed"
    FILE_REMOVED = "file_removed"
    FILE_BROUGHT_BACK = "file_brought_back"
    FILE_DELETED = "file_deleted"
    # Points went out of the archives of the memory.
    ARCHIVE_CLEARED = "archive_cleared"
    CHAT_TAKEN_IN = "chat_taken_in"
    # A person asked for the files of the repository. They leave the server with it.
    REPOSITORY_PACKED = "repository_packed"
    # A person asked for what follows from the result of a thread that was closed.
    RESULT_ASKED_FOR = "result_asked_for"
    # A person left a result that did not arrive on the branch of its thread.
    RESULT_LEFT = "result_left"
    # A person opened a closed thread again.
    THREAD_OPENED_AGAIN = "thread_opened_again"
    # The project got another owner.
    HANDED_OVER = "handed_over"
    # Its owner let another user in, gave that user another access, or took it back.
    SHARED = "shared"
    ACCESS_CHANGED = "access_changed"
    SHARE_ENDED = "share_ended"


class NoticeReason(StrEnum):
    """Why the server tells the console about a thread."""

    # Its last run ended in this state, and no other one begins by itself.
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"
    # The first agent of its run has a question.
    ASKS = "asks"
    # Its confirmed result could not be brought in. When agents tried, it is open again.
    STAYED_OUT = "stayed_out"
    # There is no request to merge for its confirmed result. It stays closed.
    NOT_REQUESTED = "not_requested"
    # A person closed it, and it is settled what became of its result.
    CLOSED = "closed"


class PointLevel(StrEnum):
    """Whose memory a point belongs to."""

    AGENT = "agent"
    THREAD = "thread"
    PROJECT = "project"


class PointState(StrEnum):
    """Whether a point holds. Only one that is in use is read by those below."""

    IN_USE = "in_use"
    # The agent that marked it took it back.
    TAKEN_BACK = "taken_back"
    # Another one took its place, or somebody said that it does not hold any more.
    OUT_OF_DATE = "out_of_date"
    # These three are for the memory of a project. Nobody decided on it yet.
    OFFERED = "offered"
    # It does not help later work.
    LEFT_OUT = "left_out"
    # A person wants no agent to read it.
    BLOCKED = "blocked"


class PointAuthor(StrEnum):
    """Who did something with a point."""

    AGENT = "agent"
    COORDINATOR = "coordinator"
    PERSON = "person"
    # Fixed code, at the end of a run or when a thread comes to rest.
    SERVER = "server"


class PackState(StrEnum):
    """How it stands with the pack of a repository that a person asked for."""

    # No worker has taken it yet.
    WAITING = "waiting"
    PACKING = "packing"
    READY = "ready"
    FAILED = "failed"


class PointChange(StrEnum):
    """What was done with a point."""

    # How it came to its level: marked by its agent, written by a person, taken in from
    # below, handed on by a run to its thread, or offered to the project.
    MARKED = "marked"
    WRITTEN = "written"
    TAKEN_IN = "taken_in"
    HANDED_ON = "handed_on"
    OFFERED = "offered"
    # What became of it there.
    REWORDED = "reworded"
    TAKEN_BACK = "taken_back"
    LEFT = "left"
    OUTCOME_SET = "outcome_set"
    PUT_TO_USE = "put_to_use"
    LEFT_OUT = "left_out"
    REPLACED = "replaced"
    OUT_OF_DATE = "out_of_date"
    BLOCKED = "blocked"
    PINNED = "pinned"
    UNPINNED = "unpinned"
    ASKED = "asked"
    UNDONE = "undone"
    ORIGINAL_REMOVED = "original_removed"


class Ability(StrEnum):
    """What an agent or a project can need of a worker."""

    MODEL = "model"
    SEARCH = "search"
    COMMANDS = "commands"
    REPOSITORY = "repository"


class AgentState(StrEnum):
    # A task for its next turn lies ready for a worker.
    READY = "ready"
    WORKING = "working"
    WAITING = "waiting"
    # The provider of its model is away. It goes on by itself after a while.
    PAUSED = "paused"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"

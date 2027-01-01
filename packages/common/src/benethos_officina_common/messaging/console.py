"""What the coordinator of a project gets, and what it asks of the server.

The console of a project is a thread of its own kind. The agent that works there
asks for something outside its own tree: the other threads of the project, its
earlier runs, and what it may change in the project when a person asks for it.

The server answers at once, so no such call ends a turn. A call that is made
again gets the answer of the first one and does nothing a second time.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Final, Literal

from pydantic import Field, TypeAdapter

from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.links import LinkAddress
from benethos_officina_common.messaging.tree import NotAllowed, TreeCall
from benethos_officina_common.texts import (
    MAX_MESSAGE,
    MAX_TEXT,
    BoundedText,
    FileName,
    FolderName,
    LongText,
    Name,
    PaperPath,
    PlainName,
    RepositoryName,
)

MAX_PAPERS: Final = 20
# What the server says to a coordinator at the start of a run.
MAX_NOTICES: Final = 12_000
MAX_OTHER_THREADS: Final = 6_000
MAX_OVERVIEW: Final = 16_000
# What threads offer to the memory of the project, what a person decided on that, and
# the findings there that are over.
MAX_OFFERED: Final = 15_000
# What a coordinator writes into a thread. The server says in front of it who writes.
MAX_THREAD_MESSAGE: Final = MAX_MESSAGE - 100


class Mode(StrEnum):
    """Who decides a matter of a project."""

    # A person, in every case.
    MANUAL = "manual"
    # The coordinator. It asks a person when it is unsure.
    AUTO = "auto"
    # The coordinator, in every case.
    AI = "ai"


class MemoryMode(StrEnum):
    """Who decides what enters the memory of a project."""

    # A person, in every case.
    MANUAL = "manual"
    # The coordinator. It asks a person when it is unsure.
    AUTO = "auto"


Papers = Annotated[tuple[PaperPath, ...], Field(max_length=MAX_PAPERS)]


# The number of a run in the line of its console. The first one has the number 1.
_Place = Annotated[int, Field(ge=1, le=1_000_000)]


class ConsoleBriefing(Message):
    """What an agent of the console gets beside what every agent gets."""

    # The number of this run. Its agent names the run with it in what it writes.
    place: _Place
    # What it carries from the earlier runs of the console: their summaries and the
    # newest answer. No text in it is cut. The first run has none.
    conversation: LongText | None
    # Whether this run folds the summaries that it gets into the one of the whole
    # conversation. It does nothing else then.
    folds: bool
    # The most characters of the summary that it writes at the end of its run.
    summary_size: Annotated[int, Field(ge=1, le=MAX_TEXT)]
    # What the server tells of the threads that came to rest or ask something, in
    # the order in which it happened. A run that a person began has none.
    notices: Annotated[BoundedText, Field(max_length=MAX_NOTICES)] | None
    # The points that threads offer to the memory of the project, and what a person
    # decided on those that the coordinator asked about.
    points: Annotated[BoundedText, Field(max_length=MAX_OFFERED)] | None
    # The threads of the project with their state, and the notes that there are.
    overview: Annotated[BoundedText, Field(max_length=MAX_OVERVIEW)]
    # The agent reads what lies below these in the repository, and nothing else.
    papers: Papers
    # Who confirms the result of a thread.
    results: Mode
    # Who answers a question of a thread.
    questions: Mode
    # What happened since its last run in threads that it has nothing to do with, in the
    # same form. No run began for it, so each run but one that folds can have it.
    other_threads: (
        Annotated[BoundedText, Field(max_length=MAX_OTHER_THREADS)] | None
    ) = None


_GivenText = Annotated[BoundedText, Field(min_length=1)]


class ListThreads(Message):
    kind: Literal["list_threads"] = "list_threads"


class OpenThread(Message):
    """Opens a thread and enters its first task."""

    kind: Literal["open_thread"] = "open_thread"
    title: Annotated[Name, Field(min_length=1)]
    task: _GivenText


class _OfThread(Message):
    # The short form of its name, which is unique in the project.
    thread: PlainName


class AddTask(_OfThread):
    """Enters a task at the end of the line of a thread."""

    kind: Literal["add_task"] = "add_task"
    task: _GivenText


class ReadThread(_OfThread):
    """Asks for the state of a thread and the record of its runs."""

    kind: Literal["read_thread"] = "read_thread"


class MessageThread(_OfThread):
    """Writes to the first agent of the run that is at work in a thread."""

    kind: Literal["message_thread"] = "message_thread"
    text: Annotated[BoundedText, Field(min_length=1, max_length=MAX_THREAD_MESSAGE)]


class AnswerThread(_OfThread):
    """Answers the question that the first agent of a thread asks."""

    kind: Literal["answer_thread"] = "answer_thread"
    answer: _GivenText


class ReleaseThread(_OfThread):
    """Lets the line of a held thread go on."""

    kind: Literal["release_thread"] = "release_thread"


class CloseThread(_OfThread):
    kind: Literal["close_thread"] = "close_thread"
    # Whether the result is confirmed and later threads build on it.
    take_result: bool


class ReadRun(Message):
    """Asks for an earlier run of the console, whole. A long one has parts."""

    kind: Literal["read_run"] = "read_run"
    # Its place in the line of the console, counted from 1.
    run: _Place
    part: _Place = 1


class AddLink(Message):
    """Adds a link to the project. One with this name gets the new address."""

    kind: Literal["add_link"] = "add_link"
    name: RepositoryName
    address: LinkAddress


class RemoveLink(Message):
    kind: Literal["remove_link"] = "remove_link"
    name: RepositoryName


class AddFolder(Message):
    """Adds a folder that the agents of the project read. The workers know it."""

    kind: Literal["add_folder"] = "add_folder"
    name: FolderName


class RemoveFolder(Message):
    kind: Literal["remove_folder"] = "remove_folder"
    name: FolderName


class ChangeInstructions(Message):
    """Changes the instructions that every agent of the project gets."""

    kind: Literal["change_instructions"] = "change_instructions"
    # What takes the place of the passage. An empty text removes it.
    new: BoundedText
    # It stands there exactly once. Without one the new text comes at the end.
    passage: _GivenText | None = None


class RemoveAttachment(Message):
    """Removes a file among the attachments, with all its versions."""

    kind: Literal["remove_attachment"] = "remove_attachment"
    name: FileName


class RemoveResult(Message):
    """Removes a file that an agent saved, with all its versions."""

    kind: Literal["remove_result"] = "remove_result"
    name: FileName


class SummarizeRun(Message):
    """Leaves a summary of the run for the later ones. A second one replaces it.

    The agent does this with its answer. No type names a tool for it.
    """

    kind: Literal["summarize_run"] = "summarize_run"
    text: _GivenText


class SummarizeConversation(Message):
    """Leaves the summary of the conversation, in place of those that it folds.

    Only a run that the server entered for it can do this.
    """

    kind: Literal["summarize_conversation"] = "summarize_conversation"
    text: _GivenText


ConsoleRequest = Annotated[
    ListThreads
    | OpenThread
    | AddTask
    | ReadThread
    | MessageThread
    | AnswerThread
    | ReleaseThread
    | CloseThread
    | ReadRun
    | AddLink
    | RemoveLink
    | AddFolder
    | RemoveFolder
    | ChangeInstructions
    | RemoveAttachment
    | RemoveResult
    | SummarizeRun
    | SummarizeConversation,
    Field(discriminator="kind"),
]


class AskConsole(TreeCall):
    """The coordinator asks for something. It does not wait for a thread."""

    request: ConsoleRequest


class Done(Message):
    """The server did what was asked. The text is meant for the model."""

    outcome: Literal["done"] = "done"
    text: BoundedText


ConsoleAnswer = Annotated[
    Done | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
CONSOLE_ANSWER: TypeAdapter[ConsoleAnswer] = TypeAdapter(ConsoleAnswer)

"""What the HTTP API of the server takes and sends about a thread and a chat.

The server and its Python client use these. The web interface generates its
types from the description that the server makes of them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Final, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from benethos_officina_common.results import ResultOfThread
from benethos_officina_common.runs import (
    FilesOfText,
    GivenText,
    RunOfThread,
)
from benethos_officina_common.states import Author, HeldFor, ThreadKind, ThreadState
from benethos_officina_common.texts import (
    GivenId,
    Name,
    PlainName,
    RemoteAddress,
    not_blank,
)
from benethos_officina_common.users import NamedUser, OwnAccess

# In characters.
MAX_CHAT_TITLE: Final = 80


class FromChat(BaseModel):
    """Where a thread stopped being a chat."""

    # The place of the last run that belonged to the chat.
    after_run: int
    moved_at: datetime


class Thread(BaseModel):
    """Runs towards one aim, one after another."""

    id: UUID
    project_id: UUID
    title: str
    # It is part of the name of its branch.
    short: str
    kind: ThreadKind
    opened_by: Author
    state: ThreadState
    # The run behind which the others wait until somebody lets the line go on, and
    # why. Nothing holds the line when they are missing.
    held_by: UUID | None
    held_for: HeldFor | None
    # Its branch with a lasting name, once a run has left work there.
    branch: str | None
    # Missing while the thread is open, unless its result stayed out.
    result: ResultOfThread | None
    # The newest result that was taken before the thread was opened again. What came
    # after it is not taken yet.
    taken_before: ResultOfThread | None = None
    # When the coordinator found its result right, and the run of the console in which
    # it did. Both are there only where a person confirms each result. An open thread
    # waits for that person then. A further task takes both away.
    checked_at: datetime | None = None
    checked_in: UUID | None = None
    opened_at: datetime
    # Missing for a thread that was opened in its project.
    from_chat: FromChat | None = None
    # The users who opened it and who closed it. Missing when no person did. The same
    # holds for every other field of a user.
    opened_by_user: NamedUser | None
    closed_by_user: NamedUser | None


class ThreadEnd(BaseModel):
    """What a person gives to close a thread."""

    model_config = ConfigDict(extra="forbid")

    # Whether its result is confirmed and is brought in, when the project does that.
    take_result: bool = False


class NewThread(BaseModel):
    """What a person gives to open a thread in a project."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[Name, Field(min_length=1), AfterValidator(not_blank)]
    # Without one the server makes it from the title.
    short: PlainName | None = None


class TextForChat(BaseModel):
    """What a person writes into a chat, also to begin one."""

    model_config = ConfigDict(extra="forbid")

    text: GivenText
    attachments: FilesOfText = ()


class ProjectForChat(BaseModel):
    """A project that is entered together with the chat that goes into it."""

    model_config = ConfigDict(extra="forbid")

    name: PlainName
    # Asks for an empty repository. A remote in its place asks for a clone of it.
    makes_repository: bool = False
    remote: RemoteAddress | None = None


class MoveOfChat(BaseModel):
    """Names the project that a chat goes into. It is one that is there or a new one."""

    model_config = ConfigDict(extra="forbid")

    project_id: UUID | None = None
    new_project: ProjectForChat | None = None

    @model_validator(mode="after")
    def _names_one(self) -> Self:
        if (self.project_id is None) == (self.new_project is None):
            raise ValueError("Name either a project or a new one.")
        return self


class ChatChange(BaseModel):
    """Another title for a chat."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[
        Name, Field(min_length=1, max_length=MAX_CHAT_TITLE), AfterValidator(not_blank)
    ]


class Chat(BaseModel):
    """A talk of a person with one agent, without a project."""

    id: UUID
    title: str
    opened_at: datetime
    # Its owner.
    opened_by_user: NamedUser | None
    # What the one who asks has there.
    access: OwnAccess
    # Each text of a person is the task of a run. The oldest comes first.
    runs: list[RunOfThread]


class NewRunOfThread(BaseModel):
    """What a person gives to enter a run in the line of a thread."""

    model_config = ConfigDict(extra="forbid")

    task: GivenText
    # The type of the first agent. Without it the server takes its own choice.
    type: GivenId | None = None
    # A line that is held goes on in the same step. Without it the run waits.
    let_line_go_on: bool = False
    attachments: FilesOfText = ()

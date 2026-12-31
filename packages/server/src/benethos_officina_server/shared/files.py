"""What is stored about a file of a project."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author
from benethos_officina_server.shared.users import Named


@dataclass(frozen=True)
class NewFile:
    """A file of a project whose parts are not all stored yet."""

    id: UUID
    project_id: UUID
    name: str
    # In bytes.
    size: int
    # The run whose agent saves it. Without one a person does.
    run_id: UUID | None
    # The path in the repository, when an agent saves a copy of a file there.
    copy_of: str | None = None
    # The same for every version of a name.
    belongs_to: FileSide = FileSide.RESULTS
    # The user, when a person saves it.
    by_id: UUID | None = None


@dataclass(frozen=True, kw_only=True)
class StoredFile(NewFile):
    # Missing until all parts are there. The first version of a name is 1.
    version: int | None
    saved_at: datetime
    # The thread of the run with its title, and the place of the run in it.
    thread_id: UUID | None
    thread: str | None
    place: int | None
    # Whether that is the console of the project.
    by_coordinator: bool
    by_user: Named | None = None


@dataclass(frozen=True, kw_only=True)
class GivenFile:
    """A file that a person sent for a text. It waits, or it went along with one."""

    id: UUID
    name: str
    # In bytes.
    size: int
    saved_at: datetime
    # Missing while it waits for its text.
    version: int | None = None
    # The run whose task the text is.
    run_id: UUID | None = None
    # The place of that run in its line.
    run_place: int | None = None
    # The name that the text knows it by, when it has another one now.
    named_before: str | None = None
    # The user who sent it.
    by_id: UUID | None = None
    # The user who alone reads it: who sent it while it waits, and who opened its chat.
    private_to: UUID | None = None


@dataclass(frozen=True, kw_only=True)
class RemovedFile:
    """A file that was removed with all its versions and is kept for some time."""

    # That of the removal. A file that is removed again gets another one.
    id: UUID
    name: str
    belongs_to: FileSide
    # In bytes, of its newest version.
    size: int
    versions: int
    removed_at: datetime
    # Whether a person or the coordinator removed it, and the user. Of one that was
    # removed before this was kept nobody can say it.
    removed_by: Author | None
    removed_by_user: Named | None
    # Whether a file of the project has its name by now.
    name_taken: bool

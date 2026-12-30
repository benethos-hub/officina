"""What is stored about a file of a project."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.messaging.files import FileSide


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
    # Whether a person saved the first version of its name.
    begun_by_person: bool

    @property
    def belongs_to(self) -> FileSide:
        """The first save of a name decides for all its versions."""
        return FileSide.ATTACHMENTS if self.begun_by_person else FileSide.RESULTS

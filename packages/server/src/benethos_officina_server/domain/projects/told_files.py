"""What a worker is told of files that are stored."""

from __future__ import annotations

from collections.abc import Collection
from typing import Final

from benethos_officina_common.messaging.files import (
    FileSide,
    FilesListed,
    ProjectFile,
    RemovedResult,
)
from benethos_officina_common.states import FilePlace
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.files import GivenFile, StoredFile
from benethos_officina_server.shared.records import Project

# How many files a worker is told of. The answer has to fit into one message.
_LISTED: Final = 500


def listed(found: Collection[StoredFile]) -> FilesListed:
    """Choose the files that a worker is told of: of each side those saved last."""
    by_age = sorted(found, key=lambda one: one.saved_at, reverse=True)
    given = [one for one in by_age if one.belongs_to == FileSide.ATTACHMENTS]
    saved = [one for one in by_age if one.belongs_to == FileSide.RESULTS]
    # Many files of one side do not push out those of the other.
    first = given[: max(_LISTED // 2, _LISTED - len(saved))]
    second = saved[: _LISTED - len(first)]
    return FilesListed(
        files=tuple(told(one) for one in (*first, *second)),
        attachments_left_out=len(given) - len(first),
        results_left_out=len(saved) - len(second),
    )


async def with_removed(
    data: Transaction, project: Project, answer: FilesListed, name: str | None = None
) -> FilesListed:
    """Add the removed results of a project whose files lie on a disk.

    Their files stay there. The worker would take each for one of a person.
    """
    if project.files_at != FilePlace.DISK:
        return answer
    found = await data.files.removed_versions(project.id, name, _LISTED)
    removed = tuple(
        RemovedResult(name=one, version=version) for one, version in found.items()
    )
    return answer.model_copy(update={"removed": removed})


def told_in_chat(file: GivenFile) -> ProjectFile:
    return ProjectFile(
        name=file.name,
        version=file.version or 1,
        size=file.size,
        belongs_to=FileSide.ATTACHMENTS,
        saved_at=file.saved_at,
        thread=None,
        by_coordinator=False,
        copy_of=None,
    )


def told(file: StoredFile) -> ProjectFile:
    return ProjectFile(
        name=file.name,
        version=file.version or 1,
        size=file.size,
        belongs_to=file.belongs_to,
        saved_at=file.saved_at,
        thread=file.thread,
        by_coordinator=file.by_coordinator,
        copy_of=file.copy_of,
    )

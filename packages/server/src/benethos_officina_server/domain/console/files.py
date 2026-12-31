"""The coordinator removes a file of its project when a person asks for it."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from benethos_officina_common.messaging.console import RemoveAttachment, RemoveResult
from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author, FilePlace
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.projects.removed_files import DAYS_KEPT
from benethos_officina_server.domain.runs.person import (
    NOBODY_ASKED,
    NOT_NAMED,
    Person,
)
from benethos_officina_server.shared.files import StoredFile
from benethos_officina_server.shared.records import Project

FileRequest = RemoveAttachment | RemoveResult

_ONE: Final = {FileSide.ATTACHMENTS: "attachment", FileSide.RESULTS: "result"}
_OTHER_SIDE: Final = {
    FileSide.ATTACHMENTS: "{name} is an attachment. remove_attachment removes it.",
    FileSide.RESULTS: "{name} is a result. remove_result removes it.",
}

# The page of the console shows what follows the first sentence of the answer. Whoever
# changes that sentence changes the page too.


async def remove_file(
    data: Transaction, project: Project, person: Person, request: FileRequest
) -> Outcome:
    """Remove a file with all its versions, or raise ``NotDoneError``.

    Only a person brings it back. So it is not enough that one took part. The person
    has to have named the file. The project is locked, together with the run.
    """
    name = request.name
    given = isinstance(request, RemoveAttachment)
    side = FileSide.ATTACHMENTS if given else FileSide.RESULTS
    versions = await data.files.versions(project.id, name)
    _refuse_what_stays(project, name, versions, side)
    if not person.took_part:
        raise NotDoneError(NOBODY_ASKED)
    if not person.named(name):
        raise NotDoneError(NOT_NAMED.format(what="file"))
    await data.files.remove(project.id, name, Author.COORDINATOR)
    text = f"The {_ONE[side]} {name} is removed."
    text += (
        " It had one version."
        if len(versions) == 1
        else f" It had {len(versions)} versions."
    )
    text += f" A person can bring it back for {DAYS_KEPT} days."
    if (path := versions[0].copy_of) is not None:
        text += f" The file {path} in the repository stays as it is."
    return Outcome(text, project_id=project.id)


def _refuse_what_stays(
    project: Project, name: str, versions: Sequence[StoredFile], side: FileSide
) -> None:
    """Refuse what no word of a person changes, so that nobody is asked in vain."""
    if project.files_at == FilePlace.DISK:
        raise NotDoneError(
            "The files of this project lie on a disk. Only a person removes one there,"
            " by hand. Suggest it in your answer."
        )
    if not versions:
        raise NotDoneError(f"The project has no file {name}.")
    if versions[0].belongs_to != side:
        raise NotDoneError(_OTHER_SIDE[versions[0].belongs_to].format(name=name))

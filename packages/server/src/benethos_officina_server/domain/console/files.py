"""The coordinator removes a result of its project when a person asks for it.

A result is a file that an agent saved.
"""

from __future__ import annotations

from collections.abc import Sequence

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import FilePlace
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.console.person import NOBODY_ASKED, Person
from benethos_officina_server.shared.files import StoredFile
from benethos_officina_server.shared.records import Project

# The page of the console shows what follows the first sentence of the answer. Whoever
# changes that sentence changes the page too.


async def remove_result(
    data: Transaction, project: Project, person: Person, name: str
) -> Outcome:
    """Remove a result with all its versions, or raise ``NotDoneError``.

    That cannot be taken back. So it is not enough that a person took part. The person
    has to have named the file. The project is locked, together with the run.
    """
    versions = await data.files.versions(project.id, name)
    _refuse_what_stays(project, name, versions)
    if not person.took_part:
        raise NotDoneError(NOBODY_ASKED)
    if not person.saw_file(name):
        raise NotDoneError(
            "The person has not named this file. Ask with ask_above and name it. One"
            " question can name several files."
        )
    await data.files.remove(project.id, name)
    text = f"The result {name} is removed."
    text += (
        " It had one version."
        if len(versions) == 1
        else f" Its {len(versions)} versions are gone."
    )
    if (path := versions[0].copy_of) is not None:
        text += f" The file {path} in the repository stays as it is."
    return Outcome(text, project_id=project.id)


def _refuse_what_stays(
    project: Project, name: str, versions: Sequence[StoredFile]
) -> None:
    """Refuse what no word of a person changes, so that nobody is asked in vain."""
    if project.files_at == FilePlace.DISK:
        raise NotDoneError(
            "The files of this project lie on a disk. Only a person removes one there,"
            " by hand. Suggest it in your answer."
        )
    if not versions:
        raise NotDoneError(f"The project has no file {name}.")
    if versions[0].belongs_to == FileSide.ATTACHMENTS:
        raise NotDoneError(
            "A person gave the project this file. Only a person removes it, on the page"
            " Attachments."
        )

"""The coordinator changes the folders of its project when a person asks for it."""

from __future__ import annotations

from benethos_officina_common.messaging.console import AddFolder, RemoveFolder
from benethos_officina_common.texts import MAX_FOLDERS
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.runs.person import (
    NOBODY_ASKED,
    NOT_NAMED,
    Person,
)
from benethos_officina_server.shared.records import Project

FolderRequest = AddFolder | RemoveFolder


async def do_with_folders(
    data: Transaction, project: Project, person: Person, request: FolderRequest
) -> Outcome:
    """Add a folder or remove one, or raise ``NotDoneError``.

    A folder that is added opens a place on the machines of the workers to every agent
    of the project. So the person has to have named it. A removed one can be added
    again.
    """
    if not person.took_part:
        raise NotDoneError(NOBODY_ASKED)
    # A person can change the project at the same time.
    locked = await data.projects.lock(project.id) or project
    folders, name = list(locked.folders), request.name
    match request:
        case AddFolder():
            _refuse_wrong(folders, person, name)
            folders.append(name)
            text = (
                f"The folder {name} is added. The agents of the threads can read it"
                " now, when a folder of this name lies at their worker. One that works"
                " already does not know of it."
            )
        case RemoveFolder():
            if name not in folders:
                raise NotDoneError(f"The project has no folder {name}.")
            folders.remove(name)
            text = f"The folder {name} is removed. It stays where it lies."
    await data.projects.change(project.id, {"folders": folders})
    return Outcome(text, project_id=project.id)


def _refuse_wrong(folders: list[str], person: Person, name: str) -> None:
    if name in folders:
        raise NotDoneError(f"The project has the folder {name} already.")
    if not person.named(name):
        raise NotDoneError(NOT_NAMED.format(what="folder"))
    if len(folders) >= MAX_FOLDERS:
        raise NotDoneError(
            f"The project has {MAX_FOLDERS} folders, which is the limit. Ask the person"
            " which one can go."
        )

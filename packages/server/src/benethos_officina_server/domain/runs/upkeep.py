"""Let an agent write the directory of the memory of a project by subject.

The server enters such a run by itself, in a thread of the project that no list shows.
"""

from __future__ import annotations

import logging
from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.states import Author, RunPurpose, RunState, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import DIRECTORY_TYPE, Catalog
from benethos_officina_server.domain.points.directory import directory_of
from benethos_officina_server.domain.runs.first_agents import add_run, first_agent
from benethos_officina_server.domain.runs.line import ENDS, Effect
from benethos_officina_server.domain.runs.live import Change
from benethos_officina_server.shared.records import NewRun, NewThread, Run

# No person can give a thread this short form, since it is no plain name.
_SHORT: Final = "_upkeep"
_TASK: Final = (
    "Write the directory of the memory of this project by subject. It may have at most"
    " {size} characters. End your run with end_directory."
)

_log = logging.getLogger(__name__)


async def write_directory_when_due(
    data: Transaction, catalog: Catalog, project_id: UUID | None
) -> Effect:
    """Enter a run that writes a directory by subject, when one is needed.

    That is so when the entries changed, their lines do not fit the size, and no such
    run works. A change by a run counts once that run has ended. The project is locked.
    """
    project = None if project_id is None else await data.projects.one(project_id)
    if project is None or project.archived_at is not None:
        return Effect()
    asked_to = await data.directories.asked_to(project.id)
    news = await data.directories.news(project.id, asked_to)
    if news is None or not news.settled:
        return Effect()
    entries = await data.points.in_use(project_id=project.id)
    # With a size of 0 a person wants no directory.
    directory = await directory_of(data, project, entries)
    if directory.fits or directory.most == 0:
        return Effect()
    line = await runs_for_directory(data, project.id)
    if any(one.state not in ENDS for one in line):
        return Effect()
    kind = catalog.type(DIRECTORY_TYPE)
    if kind is None:
        _log.warning("No directory is written: there is no type %s.", DIRECTORY_TYPE)
        return Effect()
    # It sorts what it is given and reaches nothing else, whatever its type says.
    kind = kind.model_copy(
        update={
            "tools": (),
            "spawns": (),
            "workplace": "none",
            "network": False,
            "remote": False,
            "checks": None,
            "memory": "none",
            "skills": (),
        }
    )
    # The size is read once more when the directory is given.
    task = _TASK.format(size=directory.most)
    run = NewRun(
        id=uuid4(),
        task=task,
        state=RunState.OPENED,
        entered_by=Author.SERVER,
        thread_id=await _thread_of(data, project.id),
        place=len(line) + 1,
        purpose=RunPurpose.DIRECTORY,
    )
    await data.directories.ask(project.id, news.newest)
    await add_run(data, run, first_agent(catalog, run.id, task, kind))
    return Effect(others=(run.id,), changes=(Change("memory", project_id=project.id),))


async def runs_for_directory(data: Transaction, project_id: UUID) -> list[Run]:
    """Return the runs that were to write the directory of a project, by their place."""
    thread_id = await _known_thread(data, project_id)
    return [] if thread_id is None else await data.runs.of_thread(thread_id)


async def _known_thread(data: Transaction, project_id: UUID) -> UUID | None:
    of_project = await data.threads.of_project(project_id)
    upkeep = (one.id for one in of_project if one.kind == ThreadKind.UPKEEP)
    return next(upkeep, None)


async def _thread_of(data: Transaction, project_id: UUID) -> UUID:
    """Return the thread for the upkeep of a project. The first run makes it."""
    known = await _known_thread(data, project_id)
    if known is not None:
        return known
    thread = NewThread(
        id=uuid4(),
        project_id=project_id,
        title="Upkeep",
        short=_SHORT,
        kind=ThreadKind.UPKEEP,
        opened_by=Author.SERVER,
    )
    await data.threads.add(thread)
    return thread.id

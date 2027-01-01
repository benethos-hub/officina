"""Open a thread, enter a run in its line and let the line go on.

Each of these is a part of a transaction that the caller opened.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from uuid import UUID, uuid4

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.states import Author, RunState, ThreadKind, ThreadState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.first_agents import (
    add_run,
    coordinator_of,
    first_agent,
    first_type,
    reads_earlier_runs,
)
from benethos_officina_server.domain.runs.given_files import (
    give_to_project,
    put_at_text,
    with_files,
)
from benethos_officina_server.domain.runs.line import begin_waiting, place_for_text
from benethos_officina_server.shared.projects import NewThread, Project, Thread
from benethos_officina_server.shared.runs import NewRun

# The most characters of a short form that is made from a title.
_SHORT = 40


class UnknownThreadError(Exception):
    """There is no thread with this id."""


class ShortTakenError(Exception):
    """Another thread of the project has this short form."""


class ProjectArchivedError(Exception):
    """An archived project takes no thread and no run."""


class ThreadClosedError(Exception):
    """A closed thread takes no run."""


class ConsoleError(Exception):
    """A console, or the upkeep of a project, does not take this. The text says why."""


@dataclass(frozen=True)
class NewTask:
    """A task for a thread, and who gives it."""

    text: str
    by: Author = Author.PERSON
    # The user, when a person gives it.
    by_id: UUID | None = None
    # The type of the first agent, when it is not the one for that.
    kind: str | None = None
    # Whether a line that is held goes on with it.
    go_on: bool = False
    # The ids of the files that a person sent for it.
    files: tuple[UUID, ...] = ()


async def open_thread(
    data: Transaction,
    project_id: UUID,
    title: str,
    short: str | None = None,
    by: Author = Author.PERSON,
    by_id: UUID | None = None,
) -> Thread:
    """Open a thread in a locked project.

    Without a short form it gets one from its title. ``by_id`` is the user, when a
    person opens it. Raise ``ShortTakenError`` when the short form is not free, and
    ``ProjectArchivedError``.
    """
    await refuse_archived(data, project_id)
    taken = await data.threads.shorts_of(project_id)
    if short in taken:
        raise ShortTakenError(short)
    new = NewThread(
        id=uuid4(),
        project_id=project_id,
        title=title,
        short=short or _short_form(title, taken),
        opened_by=by,
        opened_by_id=by_id,
    )
    await data.threads.add(new)
    return known(await data.threads.one(new.id), new.id)


async def enter_run(
    data: Transaction, catalog: Catalog, thread: Thread, task: NewTask
) -> tuple[UUID, tuple[UUID, ...]]:
    """Enter a run at the end of the line of a locked thread.

    In a console it goes before the notices that wait.
    Return its id and the runs that begin now. It is one of them when it need not
    wait. Raise ``ThreadClosedError`` when the thread is closed, ``ConsoleError``
    when a type is named for a run of the console or the thread is for the upkeep,
    ``ProjectArchivedError``,
    ``TextFilesError``, and what ``first_type`` and ``first_agent`` raise.
    """
    await refuse_archived(data, thread.project_id)
    refuse_upkeep(thread)
    run_id = uuid4()
    project = await data.projects.one(thread.project_id)
    last = await data.runs.last_place(thread.id)
    kind = _type(catalog, thread, project, task.kind)
    if last and thread.kind == ThreadKind.WORK:
        kind = reads_earlier_runs(kind)
    if thread.state == ThreadState.CLOSED:
        raise ThreadClosedError(str(thread.id))
    given = await give_to_project(data, project, task.files, task.by_id)
    told = with_files(task.text, given)
    root = first_agent(catalog, run_id, told, kind, project)
    if thread.result is not None:
        # It stayed out, and the thread goes on from there.
        await data.results.forget(thread.id)
    if thread.checked_at is not None:
        # Nobody has to confirm what is not final any more.
        await data.threads.forget_check(thread.id)
    if task.go_on:
        await data.threads.release(thread.id)
    if thread.kind == ThreadKind.CONSOLE:
        place = await place_for_text(data, thread.id)
    else:
        place = last + 1
    run = NewRun(
        id=run_id,
        task=task.text,
        state=RunState.WAITING,
        entered_by=task.by,
        entered_by_id=task.by_id,
        thread_id=thread.id,
        place=place,
    )
    await add_run(data, run, root)
    await put_at_text(data, run_id, given)
    return run_id, await begin_waiting(data, thread.project_id)


async def refuse_archived(data: Transaction, project_id: UUID) -> None:
    """Raise ``ProjectArchivedError`` when a project is in the archive."""
    project = await data.projects.one(project_id)
    if project is not None and project.archived_at is not None:
        raise ProjectArchivedError(str(project_id))


def refuse_upkeep(thread: Thread) -> None:
    """Raise ``ConsoleError`` for the thread in which the server alone enters runs."""
    if thread.kind == ThreadKind.UPKEEP:
        raise ConsoleError("The server keeps this thread for itself.")


async def release_line(data: Transaction, thread: Thread) -> tuple[UUID, ...]:
    """Let the line of a locked thread go on. Return the runs that begin now."""
    if not thread.held:
        return ()
    await data.threads.release(thread.id)
    return await begin_waiting(data, thread.project_id)


def known(thread: Thread | None, thread_id: UUID) -> Thread:
    """Return a thread that was read, or raise ``UnknownThreadError``."""
    if thread is None:
        raise UnknownThreadError(str(thread_id))
    return thread


def _type(
    catalog: Catalog, thread: Thread, project: Project | None, name: str | None
) -> AgentType:
    """Return the type of the first agent of a run in a thread."""
    if thread.kind == ThreadKind.WORK or project is None:
        return first_type(catalog, name, project)
    if name is not None:
        raise ConsoleError("The project names the agent of its console.")
    return coordinator_of(catalog, project)


async def free_short_form(data: Transaction, project_id: UUID, title: str) -> str:
    """Return a short form for a title that is free in a locked project."""
    return _short_form(title, await data.threads.shorts_of(project_id))


def _short_form(title: str, taken: set[str]) -> str:
    """Make a plain name from a title that no other thread has."""
    # An accent becomes a sign of its own here, and the letter stays.
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z0-9]+", "-", plain.lower())
    short = words.strip("-")[:_SHORT].strip("-") or "thread"
    if short not in taken:
        return short
    number = 2
    while f"{short}-{number}" in taken:
        number += 1
    return f"{short}-{number}"

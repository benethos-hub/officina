"""Give the histories of a project as texts, for a person who takes the project along.

Nothing looks for a secret in an event when it is stored. What has the form of a
password, a token or a key is struck here, on its way out.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Sequence
from typing import Final, TypeAlias
from uuid import UUID

from pydantic import BaseModel

from benethos_officina_common.forms_of_secrets import STRUCK
from benethos_officina_common.states import ProjectAct, ThreadKind
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.archives import PartOfArchive, TextFile, struck
from benethos_officina_server.domain.projects.steps_in_words import Steps
from benethos_officina_server.domain.projects.thread_in_words import (
    about_run,
    about_thread,
    in_one_line,
    in_words,
    listed,
    name_of,
    when,
)
from benethos_officina_server.domain.projects.threads import runs_in
from benethos_officina_server.shared.messages import MessageOfRun
from benethos_officina_server.shared.project_steps import ProjectStep
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.runs import RunOfThread, StoredEvent

# So many events are held at a time.
_AT_ONCE: Final = 100
_ABOUT: Final = (
    "`changes.md` tells what persons did with the project itself. It names what they"
    " changed, without the values.\n\n"
    "The folder `threads` holds a folder for each thread. `thread.md` in it holds the"
    " tasks, the messages of persons and the answers. Each run has two more files."
    " `run-<number>.md` tells what happened, step by step. `run-<number>.jsonl` holds"
    " every event, one in each line, in the form of the API of the server. The folder"
    " `console` holds the same for the console, and `upkeep` for the runs that kept the"
    " project in order.\n\n"
    "What has the form of a password, a token or a key is struck in these files. A mark"
    f" that begins with `{STRUCK.strip()}` stands in its place. A secret of another"
    " form is not known and stays.\n\n"
    "What an agent sent to its model, word for word, is not in this archive. What the"
    " model answered and which tools it called is."
)

# What stands between an act and the name of the user whom it is about.
_LINKS: Final = {
    ProjectAct.HANDED_OVER: "to",
    ProjectAct.SHARED: "with",
    ProjectAct.ACCESS_CHANGED: "for",
    ProjectAct.SHARE_ENDED: "with",
}

# Makes of a stored event what the API sends.
Sent: TypeAlias = Callable[[StoredEvent], BaseModel]


class Histories:
    """Gives what happened with a project and in its threads."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of_project(self, project: Project, sent: Sent) -> PartOfArchive:
        """Return every thread of a project, its console and its upkeep included.

        What persons did with the project itself comes first. What an agent reports
        after this can be missing.
        """
        async with self._database.transaction() as data:
            threads = await data.threads.of_project(project.id)
        return PartOfArchive("Histories", _ABOUT, self._files(project, threads, sent))

    async def _files(
        self, project: Project, threads: Sequence[Thread], sent: Sent
    ) -> AsyncIterator[TextFile]:
        told = _about_changes(project, await self._changes(project.id))
        yield TextFile("changes.md", project.created_at, told)
        # The oldest first.
        for thread in reversed(threads):
            async with self._database.transaction() as data:
                runs = await runs_in(data, thread.id)
                messages = await data.person_messages.of_thread(thread.id)
            folder, name = _place(thread)
            said = _said(thread, runs, messages)
            yield TextFile(f"{folder}/{name}", thread.opened_at, said)
            for run in runs:
                async with self._database.transaction() as data:
                    agents = await data.agents.of_run(run.id)
                steps = Steps(run, agents)
                path = f"{folder}/run-{run.place}"
                # The steps are taken in while the events are written.
                events = self._events(run.id, steps, sent)
                yield TextFile(f"{path}.jsonl", run.opened_at, events)
                yield TextFile(f"{path}.md", run.opened_at, steps.ended())

    async def _changes(self, project_id: UUID) -> list[ProjectStep]:
        """Return what persons did with a project, the first step first."""
        steps: list[ProjectStep] = []
        while True:
            after = steps[-1].number if steps else None
            async with self._database.transaction() as data:
                some = await data.project_steps.some(project_id, after, _AT_ONCE)
            if not some:
                return steps[::-1]
            steps += some

    async def _events(
        self, run_id: UUID, steps: Steps, sent: Sent
    ) -> AsyncIterator[str]:
        after = 0
        while True:
            async with self._database.transaction() as data:
                some = await data.events.of_run(run_id, after, _AT_ONCE)
            if not some:
                return
            after = some[-1].position
            # That takes a while, and the server answers others meanwhile.
            yield await asyncio.to_thread(_written, some, steps, sent)


def _about_changes(project: Project, steps: Sequence[ProjectStep]) -> str:
    lines = []
    for one in steps:
        about = f": {in_one_line(', '.join(one.about))}" if one.about else ""
        user = one.about_user
        whom = "" if user is None else f" {_LINKS[one.what]} {name_of(user)}"
        did = f"{name_of(one.by_user)}: {in_words(one.what)}{whom}{about}"
        lines.append(f"{when(one.time)}, {did}")
    return f"# What persons did with {project.name}\n\n{listed(lines)}\n"


def _place(thread: Thread) -> tuple[str, str]:
    """Return the folder of a thread and the name of the file for its texts."""
    if thread.kind == ThreadKind.WORK:
        return f"threads/{thread.short}_{thread.id}", "thread.md"
    return thread.kind.value, f"{thread.kind.value}.md"


async def _said(
    thread: Thread, runs: Sequence[RunOfThread], messages: Sequence[MessageOfRun]
) -> AsyncIterator[str]:
    yield about_thread(thread)
    for run in runs:
        of_run = [one for one in messages if one.run_id == run.id]
        yield await asyncio.to_thread(about_run, run, of_run)


def _written(some: Sequence[StoredEvent], steps: Steps, sent: Sent) -> str:
    """Return a line for each event and tell the steps of them."""
    lines = []
    for one in some:
        fields = sent(one).model_dump(mode="json")
        fields["data"] = struck(fields["data"])
        steps.add(one, fields["data"])
        lines.append(json.dumps(fields, ensure_ascii=False) + "\n")
    return "".join(lines)

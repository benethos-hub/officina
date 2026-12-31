"""Give the histories of a project as texts, for a person who takes the project along.

Nothing looks for a secret in an event when it is stored. What has the form of a
password, a token or a key is struck here, on its way out.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Sequence
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel

from benethos_officina_common.forms_of_secrets import STRUCK, strike_secrets
from benethos_officina_common.states import ThreadKind
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.steps_in_words import Steps
from benethos_officina_server.domain.projects.thread_in_words import (
    about_run,
    about_thread,
)
from benethos_officina_server.domain.projects.threads import runs_in
from benethos_officina_server.shared.archives import PartOfArchive, TextFile
from benethos_officina_server.shared.records import (
    MessageOfRun,
    RunOfThread,
    StoredEvent,
    Thread,
)

# So many events are held at a time.
_AT_ONCE: Final = 100
_ABOUT: Final = (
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

# Makes of a stored event what the API sends.
type Sent = Callable[[StoredEvent], BaseModel]


class Histories:
    """Gives what happened in the threads of a project."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of_project(self, project_id: UUID, sent: Sent) -> PartOfArchive:
        """Return every thread of a project, its console and its upkeep included.

        What an agent reports after this can be missing.
        """
        async with self._database.transaction() as data:
            threads = await data.threads.of_project(project_id)
        return PartOfArchive("Histories", _ABOUT, self._files(threads, sent))

    async def _files(
        self, threads: Sequence[Thread], sent: Sent
    ) -> AsyncIterator[TextFile]:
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
        fields["data"] = _struck(fields["data"])
        steps.add(one, fields["data"])
        lines.append(json.dumps(fields, ensure_ascii=False) + "\n")
    return "".join(lines)


def _struck(value: Any) -> Any:
    """Strike the secrets in every text of an event, however deep it lies."""
    if isinstance(value, str):
        return strike_secrets(value)
    if isinstance(value, dict):
        return {name: _struck(one) for name, one in value.items()}
    if isinstance(value, list):
        return [_struck(one) for one in value]
    return value

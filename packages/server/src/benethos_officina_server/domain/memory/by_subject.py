"""The directory of a memory by subject: what its writer gets and what it gives back."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from benethos_officina_common.messaging.memory import (
    MAX_ENTRIES,
    MAX_SAYS,
    MAX_SUBJECT,
    MAX_SUBJECTS,
    MAX_WORDS,
    Subject,
    WriteDirectory,
)
from benethos_officina_common.states import RunPurpose, RunState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.own import refuse_secrets
from benethos_officina_server.domain.memory.reading import found_in, words_in
from benethos_officina_server.domain.memory.with_task import from_memory
from benethos_officina_server.domain.points.directory import (
    Directory,
    directory_of,
    listed,
)
from benethos_officina_server.domain.runs.line import ENDS
from benethos_officina_server.domain.runs.upkeep import runs_for_directory
from benethos_officina_server.shared.memory import Point, SubjectOfMemory
from benethos_officina_server.shared.records import Agent, Project, Run

# How many characters the lines of the entries have that the writer gets. With the
# directory before, all of it fits into what comes from the memory.
_LINES: Final = 70_000
# How many faults of a directory one answer names.
_FAULTS: Final = 15


async def given_from_memory(data: Transaction, run: Run, agent: Agent) -> str | None:
    """Return what an agent begins with from the memory.

    The writer of a directory gets the lines of all entries, and what it is told counts
    as known from then on.
    """
    if run.purpose != RunPurpose.DIRECTORY:
        return await from_memory(data, agent)
    project = await data.projects.of_run(run.id)
    if project is None:
        return None
    news = await data.directories.news(project.id, 0)
    if news is not None:
        await data.directories.ask(project.id, news.newest)
    entries = await data.points.in_use(project_id=project.id)
    others = (await directory_of(data, project, entries)).others
    lines = listed(others, _LINES)
    parts = [
        "These entries are in use, the newest first. Each has its number, its kind and"
        " what it is for:",
        *(one.written for one in lines),
    ]
    if older := len(others) - len(lines):
        parts.append(f"Older entries that did not fit here: {older}.")
    before = await data.directories.written(project.id)
    if before is not None:
        parts += ["This is the directory before:", before.text]
    return "\n".join(parts)


async def write_directory(
    data: Transaction, agent: Agent, asked: WriteDirectory
) -> str:
    """Keep a directory by subject, or raise ``PointRefusedError``.

    The server writes its text, so that every directory has the same form.
    """
    run = await data.runs.one(agent.run_id)
    project = await data.projects.of_run(agent.run_id)
    is_writer = agent.parent_id is None and run is not None
    if not is_writer or run is None or run.purpose != RunPurpose.DIRECTORY:
        raise PointRefusedError("Only the agent that sorts the entries does this.")
    if project is None:
        raise PointRefusedError("There is no project.")
    if not 1 <= len(asked.subjects) <= MAX_SUBJECTS:
        raise PointRefusedError(
            f"The directory has {len(asked.subjects)} subjects. It needs at least 1 and"
            f" may have {MAX_SUBJECTS}."
        )
    entries = await data.points.in_use(project_id=project.id)
    subjects, faults = [], []
    for number, one in enumerate(asked.subjects, start=1):
        subject = _subject(one, entries)
        subjects.append(subject)
        faults += _faults(number, one, subject, entries)
    text = "\n".join(one.written for one in subjects)
    if len(text) > project.directory_size:
        faults.append(
            f"The directory has {len(text)} characters and may have"
            f" {project.directory_size}. The name of each subject, its sentence and its"
            " numbers or words all count."
        )
    if faults:
        more = len(faults) - _FAULTS
        shown = faults[-_FAULTS:] if more > 0 else faults
        # The size stands last, so it is always among them.
        where = "in the subjects before these"
        last = [f"There are {more} more faults, {where}."] if more > 0 else []
        raise PointRefusedError("\n".join([*shown, *last]))
    await data.directories.write(project.id, run.id, text, subjects)
    return (
        f"The directory is written. It has {len(subjects)} subjects and"
        f" {len(text)} of {project.directory_size} characters."
    )


def _subject(given: Subject, entries: Sequence[Point]) -> SubjectOfMemory:
    """Bring one subject into its form and count what its words find."""
    says = " ".join(given.says.split())
    if says and not says.endswith((".", "!", "?")):
        says += "."
    words = words_in(given.words or "")
    return SubjectOfMemory(
        name=" ".join(given.name.split()),
        says=says,
        entries=() if words else tuple(dict.fromkeys(given.entries)),
        words=" ".join(words) or None,
        found=len(found_in(entries, words)) if words else None,
    )


def _faults(
    number: int, given: Subject, subject: SubjectOfMemory, entries: Sequence[Point]
) -> list[str]:
    """Say everything that is wrong with one subject.

    An agent hears of all faults at once, since it can try only a few times.
    """
    name, says, words = subject.name, subject.says, subject.words
    try:
        refuse_secrets([name, says, words or ""])
    except PointRefusedError as error:
        # Nothing else is said of it, so that no other sentence repeats the secret.
        return [f"Subject {number}: {error}"]
    of_it = f'Subject {number}, "{name[:MAX_SUBJECT]}",'
    faults = []
    if not name or not says:
        faults.append(f"Subject {number} needs a name and a sentence.")
    if len(name) > MAX_SUBJECT:
        faults.append(
            f"{of_it} has a name of {len(name)} characters. It may have {MAX_SUBJECT}."
        )
    # The full stop that the server adds does not count.
    if (length := len(" ".join(given.says.split()))) > MAX_SAYS:
        faults.append(
            f"{of_it} has a sentence of {length} characters. It may have {MAX_SAYS}."
        )
    if words is None and not given.entries:
        faults.append(f"{of_it} has neither numbers nor words. Give one of the two.")
    if words is not None and given.entries:
        faults.append(f"{of_it} has both numbers and words. Give one of the two.")
    if words is not None and len(words.split()) > MAX_WORDS:
        faults.append(
            f"{of_it} has {len(words.split())} words to search for and may have"
            f" {MAX_WORDS}."
        )
    if subject.found == 0:
        faults.append(f'{of_it} has the words "{words}", and they find no entry.')
    return [*faults, *_faults_of_numbers(of_it, subject.entries, entries)]


def _faults_of_numbers(
    of_it: str, numbers: Sequence[int], entries: Sequence[Point]
) -> list[str]:
    if len(numbers) > MAX_ENTRIES:
        return [
            f"{of_it} names {len(numbers)} entries and may name {MAX_ENTRIES}. Give"
            " words that find them, or make two subjects of it."
        ]
    unknown = sorted(set(numbers) - {one.id for one in entries})
    if not unknown:
        return []
    gone = ", ".join(map(str, unknown))
    return [f"{of_it} names entries that are not in use: {gone}."]


@dataclass(frozen=True, kw_only=True)
class DirectoryNow:
    """What an agent gets of the entries, and how it stands with its writer."""

    directory: Directory
    # The first agent of the run that wrote what is sorted by subject.
    writer: Agent | None
    being_written: bool
    failed_run_id: UUID | None


async def directory_now(data: Transaction, project: Project) -> DirectoryNow:
    """Return the directory of a project as an agent would get it."""
    entries = await data.points.in_use(project_id=project.id)
    directory = await directory_of(data, project, entries)
    writer = None
    if directory.by_subject is not None:
        agents = await data.agents.of_run(directory.by_subject.run_id)
        writer = next((one for one in agents if one.parent_id is None), None)
    line = await runs_for_directory(data, project.id)
    newest = line[-1] if line else None
    failed = newest is not None and newest.state in (
        RunState.FAILED,
        RunState.STOPPED,
    )
    return DirectoryNow(
        directory=directory,
        writer=writer,
        being_written=newest is not None and newest.state not in ENDS,
        failed_run_id=newest.id if newest is not None and failed else None,
    )

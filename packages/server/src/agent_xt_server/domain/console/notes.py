"""The notes that the coordinator of a project keeps for its later runs.

They are texts with a name and belong to the console of the project. A person reads
and changes them too.
"""

from __future__ import annotations

from uuid import UUID

from agent_xt_common.messaging.console import (
    MAX_ALL_NOTES,
    MAX_NOTE,
    MAX_NOTES,
    ListNotes,
    ReadNote,
    RemoveNote,
    WriteNote,
)
from agent_xt_common.states import Author, ThreadKind
from agent_xt_common.texts import MAX_TEXT
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.console.outcome import NotDoneError, Outcome
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.domain.texts import shortened
from agent_xt_server.shared.records import Note, Project, Thread

# The layers above take this from here and not from the data.
__all__ = ["Note", "NoteRefusedError", "Notes", "UnknownNoteError"]

NoteRequest = ListNotes | ReadNote | WriteNote | RemoveNote

# How much of the first line of a note stands in the list.
_FIRST_LINE = 100


class UnknownNoteError(Exception):
    """The console has no note with this name."""


class NoteRefusedError(Exception):
    """A note does not fit beside the others. The text says why."""


class Notes:
    """What a person does with the notes of a coordinator."""

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def every(self, project_id: UUID) -> list[Note]:
        """Return the notes in the order of their names.

        Raise ``UnknownProjectError`` when there is no such project.
        """
        async with self._database.transaction() as data:
            console = await _console(data, project_id)
            return await data.notes.every(console.id)

    async def write(self, project_id: UUID, name: str, text: str) -> Note:
        """Write a note, in place of one with the same name.

        Raise ``UnknownProjectError`` or ``NoteRefusedError``.
        """
        async with self._database.transaction() as data:
            await data.projects.lock(project_id)
            console = await _console(data, project_id)
            await _write(data, console, name, text, Author.PERSON)
            note = await data.notes.one(console.id, name)
        self._tell(console)
        if note is None:
            raise UnknownNoteError(name)
        return note

    async def remove(self, project_id: UUID, name: str) -> None:
        """Remove a note. Raise ``UnknownProjectError`` or ``UnknownNoteError``."""
        async with self._database.transaction() as data:
            await data.projects.lock(project_id)
            console = await _console(data, project_id)
            if not await data.notes.remove(console.id, name):
                raise UnknownNoteError(name)
        self._tell(console)

    def _tell(self, console: Thread) -> None:
        change = Change("thread", thread_id=console.id, project_id=console.project_id)
        self._live.put(change)


async def do_with_notes(
    data: Transaction, project: Project, request: NoteRequest
) -> Outcome:
    """Do what the coordinator asks, or raise ``NotDoneError``."""
    console = await _console(data, project.id)
    match request:
        case ListNotes():
            notes = await data.notes.every(console.id)
            return Outcome(shortened(list_of_notes(notes), MAX_TEXT))
        case ReadNote(name=name):
            note = await data.notes.one(console.id, name)
            if note is None:
                raise NotDoneError(f"You have no note {name}.")
            return Outcome(note.text)
        case WriteNote(name=name, text=text):
            try:
                await _write(data, console, name, text, Author.COORDINATOR)
            except NoteRefusedError as error:
                raise NotDoneError(str(error)) from None
            return Outcome(f"The note {name} is written.", thread=console)
        case RemoveNote(name=name):
            if not await data.notes.remove(console.id, name):
                raise NotDoneError(f"You have no note {name}.")
            return Outcome(f"The note {name} is removed.", thread=console)


def list_of_notes(notes: list[Note]) -> str:
    """Write one line for each note, with the first line of its text."""
    if not notes:
        return "You keep no note yet."
    return "\n".join(f"- {one.name}: {_first_line(one.text)}" for one in notes)


def _first_line(text: str) -> str:
    line = next((one.strip() for one in text.splitlines() if one.strip()), "")
    return line if len(line) <= _FIRST_LINE else f"{line[:_FIRST_LINE]}..."


async def _console(data: Transaction, project_id: UUID) -> Thread:
    """Return the console of a project, or raise ``UnknownProjectError``."""
    for one in await data.threads.of_project(project_id):
        if one.kind == ThreadKind.CONSOLE:
            return one
    raise UnknownProjectError(str(project_id))


async def _write(
    data: Transaction, console: Thread, name: str, text: str, by: Author
) -> None:
    """Write a note unless there are too many. The project is locked."""
    if len(text) > MAX_NOTE:
        raise NoteRefusedError(f"A note has at most {MAX_NOTE} characters.")
    others = [one for one in await data.notes.every(console.id) if one.name != name]
    if len(others) >= MAX_NOTES:
        raise NoteRefusedError(f"There are {MAX_NOTES} notes, which is the limit.")
    if sum(len(one.text) for one in others) + len(text) > MAX_ALL_NOTES:
        raise NoteRefusedError(
            f"All notes together have at most {MAX_ALL_NOTES} characters. Shorten or"
            " remove another one."
        )
    await data.notes.write(console.id, name, text, by)

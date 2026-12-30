"""The notes that the coordinator of a project keeps for its later runs.

A note is a point at the level of the console. It is in use as soon as it is written.
The first agent of a run in the console reads the notes, and a person does. Nobody else
gets one.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.messaging.memory import (
    MAX_ALL_NOTES,
    MAX_NOTES,
    ChangePoint,
    PointKind,
    TakeBackPoint,
    WriteNote,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.own import refuse_long_text, refuse_secrets
from benethos_officina_server.domain.memory.reach import console_for_notes, console_of
from benethos_officina_server.domain.points.decisions import Decision, set_fields
from benethos_officina_server.domain.points.lines import in_one_line
from benethos_officina_server.shared.memory import Change, NewPoint, Point
from benethos_officina_server.shared.records import Agent

# How much of the first line of a note stands in a list.
_FIRST_LINE = 100


@dataclass(frozen=True)
class Note:
    """A note with everything that was done with it, the oldest first."""

    point: Point
    changes: tuple[Change, ...]

    @property
    def is_of_person(self) -> bool:
        """Say whether a person wrote it or changed it last."""
        return self.changes[-1].by == PointAuthor.PERSON


async def notes_in(data: Transaction, console_id: UUID) -> list[Note]:
    """Return the notes in use of a console, the one changed last first."""
    points = await data.points.notes_in_use(console_id)
    changes = await data.points.changes_of(*(one.id for one in points))
    notes = [
        Note(point, tuple(one for one in changes if one.point_id == point.id))
        for point in points
    ]
    return sorted(notes, key=lambda one: -one.changes[-1].position)


async def console_in(data: Transaction, project_id: UUID) -> UUID | None:
    """Return the console of a project. Without one there is no such project."""
    threads = await data.threads.of_project(project_id)
    consoles = [one.id for one in threads if one.kind == ThreadKind.CONSOLE]
    return consoles[0] if consoles else None


async def add_note(
    data: Transaction,
    decision: Decision,
    console: tuple[UUID, UUID],
    text: str,
) -> int:
    """Write a note and return its number, or raise ``PointRefusedError``.

    ``console`` holds the ids of the project and of its console. The project is locked.
    """
    project_id, console_id = console
    _refuse_words(text)
    known = [one.text for one in await data.points.notes_in_use(console_id)]
    _refuse_too_much([*known, text])
    number = await data.points.add(
        NewPoint(
            level=PointLevel.THREAD,
            project_id=project_id,
            thread_id=console_id,
            kind=PointKind.NOTE,
            text=text,
            found_by=decision.agent_id,
        )
    )
    # When the note is taken back it is out of use, since nothing was there before.
    before = {"state": PointState.TAKEN_BACK}
    await data.points.note(decision.step(number, PointChange.WRITTEN, before))
    return number


async def word_note(
    data: Transaction, decision: Decision, note: Point, text: str
) -> None:
    """Word a note anew. Its project is locked."""
    _refuse_words(text)
    known = await _in_use_beside(data, note)
    _refuse_too_much([*known, text])
    await set_fields(data, decision, note, PointChange.REWORDED, text=text)


async def take_note_back(data: Transaction, decision: Decision, note: Point) -> None:
    new = {"state": PointState.TAKEN_BACK}
    await set_fields(data, decision, note, PointChange.TAKEN_BACK, **new)


async def refuse_without_room(data: Transaction, note: Point) -> None:
    """Refuse an undo when the notes have no room for what came back with it."""
    if note.thread_id is not None:
        notes = await data.points.notes_in_use(note.thread_id)
        _refuse_too_much([one.text for one in notes])


async def _in_use_beside(data: Transaction, note: Point) -> list[str]:
    if note.thread_id is None:
        return []
    notes = await data.points.notes_in_use(note.thread_id)
    return [one.text for one in notes if one.id != note.id]


def _refuse_words(text: str) -> None:
    refuse_long_text(PointKind.NOTE, text)
    refuse_secrets([text])


def _refuse_too_much(texts: Collection[str]) -> None:
    if len(texts) > MAX_NOTES:
        raise PointRefusedError(
            f"There are {MAX_NOTES} notes, which is the limit. Take back one that is"
            " needed no more."
        )
    if sum(map(len, texts)) > MAX_ALL_NOTES:
        raise PointRefusedError(
            f"All notes together have at most {MAX_ALL_NOTES} characters. Shorten"
            " another one or take it back."
        )


# What the coordinator asks.


async def write_note(data: Transaction, agent: Agent, asked: WriteNote) -> str:
    """Write a note for the later runs of a console."""
    console_id = await console_for_notes(data, agent)
    project = await console_of(data, agent)
    if console_id is None or project is None:
        raise PointRefusedError(
            "Only the coordinator in the console of a project keeps notes."
        )
    await data.projects.lock(project.id)
    where = (project.id, console_id)
    number = await add_note(data, _by(agent), where, asked.text)
    return f"Note {number} is written."


async def note_of(data: Transaction, agent: Agent, number: int) -> Point | None:
    """Return a note in use of the console in which an agent works, and lock it.

    ``None`` means that the agent reads no such note. It is told nothing more then.
    """
    console_id = await console_for_notes(data, agent)
    found = await data.points.one(number)
    if (
        console_id is None
        or found is None
        or not found.is_note
        or found.thread_id != console_id
    ):
        return None
    if found.project_id is not None:
        await data.projects.lock(found.project_id)
    note = await data.points.lock(number)
    if note is None or note.state != PointState.IN_USE:
        raise PointRefusedError(f"Note {number} is not in use any more.")
    return note


async def change_note(
    data: Transaction, agent: Agent, note: Point, asked: ChangePoint
) -> str:
    if asked.reason or asked.evidence:
        raise PointRefusedError("A note has words alone, so only its text can change.")
    if asked.text is None or asked.text == note.text:
        raise PointRefusedError(f"Nothing would change in note {note.id}.")
    await word_note(data, _by(agent), note, asked.text)
    return f"Note {note.id} is changed."


async def take_back_note(
    data: Transaction, agent: Agent, note: Point, asked: TakeBackPoint
) -> str:
    refuse_secrets([asked.reason])
    await take_note_back(data, _by(agent, asked.reason), note)
    return f"Note {note.id} is taken back."


def _by(agent: Agent, reason: str = "") -> Decision:
    return Decision(
        by=PointAuthor.COORDINATOR,
        agent_id=agent.id,
        run_id=agent.run_id,
        reason=reason,
    )


# What the coordinator reads.


def list_of_notes(notes: Sequence[Note]) -> str:
    """Write one line for each note, with its number and the first line of its text."""
    if not notes:
        return "You keep no note yet."
    lines = [f"- {one.point.id}{_of_person(one)}: {_first_line(one)}" for one in notes]
    return "\n".join(lines)


def note_in_a_list(note: Note) -> str:
    """Write a note as one line among the points of a console."""
    return (
        f"- {note.point.id}, note, of this console{_of_person(note)}:"
        f" {_first_line(note)}"
    )


def whole_note(note: Note) -> str:
    """Write everything that the coordinator reads of a note."""
    first, last = note.changes[0], note.changes[-1]
    text = f"Note {note.point.id}, {_written(first)}"
    if len(note.changes) > 1:
        by = "a person" if last.by == PointAuthor.PERSON else "you"
        text += f" It was changed last by {by} on {_day(last)}."
    quoted = [f"> {line}" for line in note.point.text.splitlines()]
    return "\n".join([text, *quoted])


def _written(change: Change) -> str:
    by = "a person" if change.by == PointAuthor.PERSON else "you"
    return f"written by {by} on {_day(change)}."


def _day(change: Change) -> str:
    return change.time.date().isoformat()


def _of_person(note: Note) -> str:
    return ", changed last by a person" if note.is_of_person else ""


def _first_line(note: Note) -> str:
    lines = (one for one in note.point.text.splitlines() if one.strip())
    line = in_one_line(next(lines, ""))
    return line if len(line) <= _FIRST_LINE else f"{line[:_FIRST_LINE]}..."

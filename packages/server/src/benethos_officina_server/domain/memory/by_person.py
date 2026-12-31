"""What a person does with the memory of a project."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Literal, TypedDict, Unpack
from uuid import UUID

from benethos_officina_common.messaging.memory import Evidence, PointKind
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
    ProjectAct,
)
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.memory.clearing import Cleared, clear
from benethos_officina_server.domain.memory.decided import what_was_decided
from benethos_officina_server.domain.memory.errors import (
    PointRefusedError,
    UnknownProjectError,
)
from benethos_officina_server.domain.memory.notes import (
    add_note,
    console_in,
    refuse_without_room,
    take_note_back,
    word_note,
)
from benethos_officina_server.domain.memory.own import refuse_long_text, refuse_secrets
from benethos_officina_server.domain.memory.stories import UnknownPointError
from benethos_officina_server.domain.points.decisions import (
    Decision,
    block,
    first_outcome,
    lose_place,
    put_to_use,
    set_fields,
)
from benethos_officina_server.domain.points.pins import characters_over
from benethos_officina_server.domain.points.places import (
    entries_that_go,
    take_place_in_thread,
)
from benethos_officina_server.domain.points.undoing import NothingToUndoError, undo
from benethos_officina_server.domain.runs.line import Effect, pass_on_the_rest
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.upkeep import write_directory_when_due
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.memory import NewPoint, Point

__all__ = [
    "EntryFields",
    "MemoryByPerson",
    "NewEntry",
    "PointRefusedError",
    "UnknownPointError",
    "UnknownProjectError",
    "Verdict",
]


@dataclass(frozen=True, kw_only=True)
class Verdict:
    """What a person says about a point that was offered."""

    answer: Literal["take", "leave"]
    reason: str = ""
    # The words, the line and the kind of the entry, when they are not those of the
    # point.
    text: str | None = None
    line: str | None = None
    kind: PointKind | None = None
    # Whether the entries that it would replace hold beside it.
    both_hold: bool = False


@dataclass(frozen=True, kw_only=True)
class NewEntry:
    """What a person writes into the memory of a project."""

    kind: PointKind
    text: str
    line: str = ""
    reason: str = ""
    evidence: tuple[Evidence, ...] = ()
    pinned: bool = False
    # The entries whose place it takes.
    replaces: tuple[int, ...] = ()


class EntryFields(TypedDict, total=False):
    """What changes in an entry. A field that is missing stays."""

    kind: PointKind
    text: str
    line: str
    reason: str
    evidence: tuple[Evidence, ...]
    pinned: bool


class MemoryByPerson:
    """Does at once what a person wants. No run is started for it.

    ``by`` is the user who wants it. Each request raises ``UnknownPointError``, or
    ``PointRefusedError`` with the reason.
    """

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def decide(
        self, number: int, verdict: Verdict, *, by: UUID | None = None
    ) -> None:
        """Take an offered point into the memory of its project, or leave it out."""
        refuse_secrets([verdict.text or "", verdict.line or "", verdict.reason])
        async with self._database.transaction() as data:
            offer = await _of_project(data, number)
            if offer.state != PointState.OFFERED:
                raise PointRefusedError(
                    await what_was_decided(data, offer, to_person=True)
                )
            decision = _of_person(by, verdict.reason)
            if verdict.answer == "leave":
                new = {"state": PointState.LEFT_OUT, "for_person": False}
                await set_fields(data, decision, offer, PointChange.LEFT_OUT, **new)
            else:
                await _take(data, decision, offer, verdict)
            # The next run of the console hears of what the coordinator asked.
            await data.points.tell([offer.id], None)
            due = await self._directory(offer.project_id, data)
        await self._tell(offer, due)

    async def write(
        self, project_id: UUID, new: NewEntry, *, by: UUID | None = None
    ) -> int:
        """Write an entry and return its number. It is in use at once.

        Raise ``UnknownProjectError``.
        """
        _refuse_words(new)
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            if project.archived_at is not None:
                raise PointRefusedError(_IN_ARCHIVE)
            replaced = [
                _in_use(await _of_project(data, one, project_id))
                for one in dict.fromkeys(new.replaces)
            ]
            number = await data.points.add(
                NewPoint(
                    level=PointLevel.PROJECT,
                    project_id=project_id,
                    kind=new.kind,
                    text=new.text,
                    line=new.line,
                    reason=new.reason,
                    evidence=new.evidence,
                    outcome=first_outcome(new.kind),
                )
            )
            entry = await _of_project(data, number, project_id)
            decision = _of_person(by)
            for one in replaced:
                await lose_place(data, decision, one, replaced_by=number)
            wants_pin = new.pinned or any(one.pinned for one in replaced)
            over = await characters_over(data, entry) if wants_pin else None
            if new.pinned:
                _refuse_too_many(over)
            # When it is taken back it is left out, since nothing was there before.
            left_out = {"state": PointState.LEFT_OUT, "pinned": False}
            step = decision.step(number, PointChange.WRITTEN, left_out)
            pinned = wants_pin and over is None
            await data.points.change(step, {"pinned": pinned})
            due = await self._directory(entry.project_id, data)
        await self._tell(entry, due)
        return number

    async def write_note(
        self, project_id: UUID, text: str, *, by: UUID | None = None
    ) -> int:
        """Write a note for the coordinator of a project and return its number.

        Raise ``UnknownProjectError``.
        """
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            console_id = await console_in(data, project_id)
            if project is None or console_id is None:
                raise UnknownProjectError(str(project_id))
            if project.archived_at is not None:
                raise PointRefusedError(_IN_ARCHIVE)
            decision = _of_person(by)
            number = await add_note(data, decision, (project_id, console_id), text)
        self._live.put(Change("memory", project_id=project_id))
        return number

    async def take_back(
        self, number: int, reason: str = "", *, by: UUID | None = None
    ) -> None:
        """Take back a note of a coordinator. It stays stored."""
        refuse_secrets([reason])
        async with self._database.transaction() as data:
            note = await _of_project(data, number, with_notes=True)
            if not note.is_note:
                raise PointRefusedError(f"Point {number} is no note.")
            decision = _of_person(by, reason)
            await take_note_back(data, decision, _in_use(note))
            due = await self._directory(note.project_id, data)
        await self._tell(note, due)

    async def change(
        self,
        number: int,
        *,
        why: str = "",
        by: UUID | None = None,
        **fields: Unpack[EntryFields],
    ) -> None:
        """Change the words of an entry in use, its kind or its pin.

        Of a note only the words can change.
        """
        async with self._database.transaction() as data:
            entry = _in_use(await _of_project(data, number, with_notes=True))
            if entry.is_note:
                refuse_secrets([why])
                decision = _of_person(by, why)
                await _change_note(data, decision, entry, fields)
            else:
                await _change_entry(data, _of_person(by, why), entry, fields)
            due = await self._directory(entry.project_id, data)
        await self._tell(entry, due)

    async def block(
        self, number: int, reason: str = "", *, by: UUID | None = None
    ) -> None:
        """Keep a point of a project from every agent, in whatever state it is."""
        refuse_secrets([reason])
        async with self._database.transaction() as data:
            entry = await _of_project(data, number)
            if entry.state == PointState.BLOCKED:
                raise PointRefusedError(f"Point {number} is blocked already.")
            await block(data, _of_person(by, reason), entry)
            if entry.for_person and entry.question is not None:
                # The next run of the console hears that its question is settled.
                await data.points.tell([entry.id], None)
            due = await self._directory(entry.project_id, data)
        await self._tell(entry, due)

    async def use_again(
        self,
        number: int,
        reason: str = "",
        *,
        both_hold: bool = False,
        by: UUID | None = None,
    ) -> None:
        """Put a point to use that is out of date or was left out.

        What goes for it loses its place, unless both hold.
        """
        refuse_secrets([reason])
        async with self._database.transaction() as data:
            entry = await _of_project(data, number)
            if entry.state not in (PointState.OUT_OF_DATE, PointState.LEFT_OUT):
                raise PointRefusedError(
                    f"Point {number} is not out of date and was not left out."
                )
            decision = _of_person(by, reason)
            await _use(data, decision, entry, both_hold=both_hold)
            due = await self._directory(entry.project_id, data)
        await self._tell(entry, due)

    async def undo(
        self, number: int, reason: str = "", *, by: UUID | None = None
    ) -> None:
        """Take back the newest decision on a point of a project or on a note."""
        refuse_secrets([reason])
        async with self._database.transaction() as data:
            point = await _of_project(data, number, with_notes=True)
            try:
                await undo(data, _of_person(by, reason), point)
            except NothingToUndoError as error:
                raise PointRefusedError(str(error)) from None
            if point.is_note:
                await refuse_without_room(data, point)
            due = await self._directory(point.project_id, data)
        await self._tell(point, due)

    async def clear(
        self, project_id: UUID, what: Cleared, seen: str, *, by: UUID | None = None
    ) -> None:
        """Remove from the archives of a project what ``Archive`` said. It is gone then.

        ``seen`` names the points. Raise ``UnknownProjectError``.
        """
        async with self._database.transaction() as data:
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            if project.archived_at is not None:
                raise PointRefusedError(_IN_ARCHIVE)
            decision = _of_person(by)
            await clear(data, project_id, what, seen, decision)
            act = ProjectAct.ARCHIVE_CLEARED
            await data.project_steps.add(project_id, act, by, what)
        self._live.put(Change("memory", project_id=project_id))

    async def _directory(self, project_id: UUID | None, data: Transaction) -> Effect:
        """Let a directory be written when what a person did calls for one."""
        return await write_directory_when_due(data, self._catalog, project_id)

    async def _tell(self, point: Point, due: Effect) -> None:
        self._live.put(Change("memory", project_id=point.project_id))
        await pass_on_the_rest(due, self._tasks, self._live)


_IN_ARCHIVE = "The project is in the archive."


def _of_person(by: UUID | None, reason: str = "") -> Decision:
    return Decision(by=PointAuthor.PERSON, by_id=by, reason=reason)


def _refuse_words(entry: NewEntry | Point) -> None:
    refuse_long_text(entry.kind, entry.text)
    given = [entry.text, entry.line, entry.reason]
    refuse_secrets([*given, *(one.text for one in entry.evidence)])


def _refuse_too_many(over: tuple[int, int] | None) -> None:
    if over is not None:
        count, most = over
        raise PointRefusedError(
            f"The pinned entries would have {count} characters. They may have {most}."
        )


async def _use(
    data: Transaction,
    decision: Decision,
    entry: Point,
    *,
    both_hold: bool,
    text: str | None = None,
    line: str | None = None,
    kind: PointKind | None = None,
) -> None:
    """Put a point to use. What goes for it loses its place, unless both hold."""
    found = [] if both_hold else await entries_that_go(data, entry)
    goes = [one for one in found if one.state in (PointState.IN_USE, _OFFERED)]
    await put_to_use(
        data, decision, entry, text=text, line=line, kind=kind, replaces=goes
    )
    await take_place_in_thread(data, decision, entry, both_hold=both_hold)


_OFFERED = PointState.OFFERED


async def _take(
    data: Transaction, decision: Decision, offer: Point, verdict: Verdict
) -> None:
    refuse_long_text(verdict.kind or offer.kind, verdict.text or offer.text)
    await _use(
        data,
        decision,
        offer,
        both_hold=verdict.both_hold,
        text=verdict.text,
        line=verdict.line,
        kind=verdict.kind,
    )


def _in_use(entry: Point) -> Point:
    if entry.state != PointState.IN_USE:
        raise PointRefusedError(f"Point {entry.id} is not in use.")
    return entry


async def _of_project(
    data: Transaction,
    number: int,
    project_id: UUID | None = None,
    *,
    with_notes: bool = False,
) -> Point:
    """Lock a point of a project, with the project before it.

    With ``project_id`` it has to be one of that project. ``with_notes`` allows a note
    of its coordinator too.
    """
    found = await data.points.one(number)
    # One without a project is of a chat. It exists for the user of the chat alone.
    if found is None or found.project_id is None:
        raise UnknownPointError(str(number))
    fits = found.level == PointLevel.PROJECT or (with_notes and found.is_note)
    if not fits:
        raise PointRefusedError(f"Point {number} is not one of a project.")
    if project_id not in (None, found.project_id):
        raise PointRefusedError(f"Point {number} is one of another project.")
    # The end of a run and the coordinator take the project first as well.
    project = await data.projects.lock(found.project_id)
    if project is None or project.archived_at is not None:
        raise PointRefusedError(_IN_ARCHIVE)
    point = await data.points.lock(number)
    if point is None:
        raise UnknownPointError(str(number))
    return point


async def _change_note(
    data: Transaction, decision: Decision, note: Point, fields: EntryFields
) -> None:
    if fields.keys() - {"text"}:
        raise PointRefusedError("Only the words of a note can change.")
    text = fields.get("text", note.text)
    if text != note.text:
        await word_note(data, decision, note, text)


async def _change_entry(
    data: Transaction, decision: Decision, entry: Point, fields: EntryFields
) -> None:
    new: dict[str, Any] = {
        name: value for name, value in fields.items() if value != getattr(entry, name)
    }
    wanted = replace(entry, **new)
    _refuse_words(wanted)
    refuse_secrets([decision.reason])
    if wanted.pinned:
        _refuse_too_many(await characters_over(data, wanted))
    pinned = new.pop("pinned", None)
    if "kind" in new:
        new["outcome"] = first_outcome(wanted.kind)
        new["outcome_reason"] = ""
    if new:
        await set_fields(data, decision, entry, PointChange.REWORDED, **new)
    if pinned is not None:
        what = PointChange.PINNED if pinned else PointChange.UNPINNED
        await set_fields(data, decision, entry, what, pinned=pinned)

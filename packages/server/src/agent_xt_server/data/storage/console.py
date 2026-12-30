"""Read and write what the console of a project needs."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Row, delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as insert_or_change
from sqlalchemy.ext.asyncio import AsyncConnection

from agent_xt_common.messages import answer_from_bytes, to_bytes
from agent_xt_common.messaging.console import (
    CONSOLE_ANSWER,
    AskConsole,
    ConsoleAnswer,
)
from agent_xt_common.messaging.memory import AskMemory
from agent_xt_common.states import Author, NoticeReason
from agent_xt_server.data.storage.tables import (
    answered_requests,
    notes,
    notices,
    runs,
    threads,
)
from agent_xt_server.shared.records import NewNotice, Note, Notice


class NoticeTable:
    """What the server told the consoles, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, notice: NewNotice) -> None:
        await self._connection.execute(insert(notices).values(asdict(notice)))

    async def of_run(self, run_id: UUID) -> list[Notice]:
        """Return the notices of a run of a console, in their order."""
        rows = await self._connection.execute(
            _NOTICES.where(notices.c.run_id == run_id)
        )
        return [_notice(row) for row in rows]

    async def of_console(self, thread_id: UUID) -> list[Notice]:
        """Return the notices of every run of a console, in their order."""
        rows = await self._connection.execute(
            _NOTICES.join(runs, runs.c.id == notices.c.run_id).where(
                runs.c.thread_id == thread_id
            )
        )
        return [_notice(row) for row in rows]


# The run that a notice tells of.
_about = runs.alias()
# A notice with what is to be said about its thread.
_NOTICES = (
    select(
        notices,
        threads.c.title,
        threads.c.short,
        threads.c.opened_by,
        _about.c.place,
    )
    .join(threads, threads.c.id == notices.c.thread_id)
    .join(_about, _about.c.id == notices.c.about)
    .order_by(notices.c.position)
)


class NoteTable:
    """The notes of the coordinators, inside one transaction.

    They belong to the thread that is the console of the project.
    """

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(self, thread_id: UUID) -> list[Note]:
        """Return the notes of a console in the order of their names."""
        rows = await self._connection.execute(
            select(notes).where(notes.c.thread_id == thread_id).order_by(notes.c.name)
        )
        return [_note(row) for row in rows]

    async def one(self, thread_id: UUID, name: str) -> Note | None:
        rows = await self._connection.execute(
            select(notes).where(notes.c.thread_id == thread_id, notes.c.name == name)
        )
        row = rows.one_or_none()
        return None if row is None else _note(row)

    async def write(self, thread_id: UUID, name: str, text: str, by: Author) -> None:
        """Write a note, in place of one with the same name."""
        what = {"text": text, "written_by": by, "written_at": func.now()}
        await self._connection.execute(
            insert_or_change(notes)
            .values(thread_id=thread_id, name=name, **what)
            .on_conflict_do_update(index_elements=["thread_id", "name"], set_=what)
        )

    async def remove(self, thread_id: UUID, name: str) -> bool:
        """Remove a note. Return ``False`` when there is none."""
        removed = await self._connection.scalar(
            delete(notes)
            .where(notes.c.thread_id == thread_id, notes.c.name == name)
            .returning(notes.c.name)
        )
        return removed is not None


class AnsweredTable:
    """The answers to requests that are answered at once, inside one transaction.

    A request is known by its agent, the step with the answer of the model, and the
    id of the call.
    """

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def one(
        self, call: AskConsole | AskMemory
    ) -> tuple[bool, ConsoleAnswer] | None:
        """Return the answer that a call got before.

        The first value says whether the call asked for the same then.
        """
        rows = await self._connection.execute(
            select(answered_requests.c.request, answered_requests.c.answer).where(
                answered_requests.c.agent_id == call.agent_id,
                answered_requests.c.step == call.step,
                answered_requests.c.call_id == call.call_id,
            )
        )
        row = rows.one_or_none()
        if row is None:
            return None
        answer = answer_from_bytes(CONSOLE_ANSWER, json.dumps(row.answer).encode())
        return row.request == _as_json(call.request), answer

    async def add(self, call: AskConsole | AskMemory, answer: ConsoleAnswer) -> None:
        await self._connection.execute(
            insert(answered_requests).values(
                agent_id=call.agent_id,
                step=call.step,
                call_id=call.call_id,
                request=_as_json(call.request),
                answer=_as_json(answer),
            )
        )


def _as_json(message: BaseModel) -> Any:
    return json.loads(to_bytes(message))


def _notice(row: Row[*tuple[Any, ...]]) -> Notice:
    return Notice(
        run_id=row.run_id,
        thread_id=row.thread_id,
        about=row.about,
        reason=NoticeReason(row.reason),
        text=row.text,
        time=row.time,
        thread=row.title,
        short=row.short,
        opened_by=Author(row.opened_by),
        place=row.place,
    )


def _note(row: Row[*tuple[Any, ...]]) -> Note:
    return Note(
        name=row.name,
        text=row.text,
        written_by=Author(row.written_by),
        written_at=row.written_at,
    )

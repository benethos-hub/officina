"""Read and write what the console of a project needs."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Row, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messages import answer_from_bytes, to_bytes
from benethos_officina_common.messaging.console import (
    CONSOLE_ANSWER,
    AskConsole,
    ConsoleAnswer,
)
from benethos_officina_common.messaging.memory import AskMemory
from benethos_officina_common.states import Author, NoticeReason
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.threads import (
    answered_requests,
    notices,
    runs,
    threads,
)
from benethos_officina_server.shared.notices import (
    NewNotice,
    Notice,
)


class NoticeTable:
    """What the server told the consoles, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, notice: NewNotice) -> None:
        await self._connection.execute(insert(notices).values(asdict(notice)))

    async def forget_waiting(self, thread_id: UUID) -> None:
        """Delete what waits of a thread, since something newer is to be told."""
        of_thread = select(runs.c.id).where(runs.c.thread_id == thread_id)
        await self._connection.execute(
            delete(notices).where(_WAITS, notices.c.about.in_(of_thread))
        )

    async def give_waiting(self, project_id: UUID, run_id: UUID) -> None:
        """Let a run of the console of a project take along what waits for one."""
        of_project = (
            select(runs.c.id)
            .join(threads, threads.c.id == runs.c.thread_id)
            .where(threads.c.project_id == project_id)
        )
        await self._connection.execute(
            update(notices)
            .where(_WAITS, notices.c.about.in_(of_project))
            .values(run_id=run_id)
        )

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


_WAITS = notices.c.run_id.is_(None)
# The run that a notice tells of.
_about = runs.alias()
# A notice with what is to be said about its thread.
_NOTICES = (
    select(
        *by_key(*notices.c),
        _about.c.thread_id,
        threads.c.title,
        threads.c.short,
        threads.c.opened_by,
        _about.c.place,
    )
    .join(_about, _about.c.id == notices.c.about)
    .join(threads, threads.c.id == _about.c.thread_id)
    .order_by(notices.c.position)
)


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

    async def refusals(self, agent_id: UUID) -> list[str]:
        """Return the reasons with which requests of an agent were refused."""
        reason = answered_requests.c.answer["reason"].astext
        found = await self._connection.scalars(
            select(reason)
            .where(answered_requests.c.agent_id == agent_id)
            .where(reason.is_not(None))
        )
        return list(found)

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
        wakes=row.wakes,
        time=row.time,
        thread=row.title,
        short=row.short,
        opened_by=Author(row.opened_by),
        place=row.place,
    )

"""Read and write the files that go along with the texts of persons."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, case, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.files import FILE_PART, FileSide
from benethos_officina_server.data.storage.tables.files import (
    file_parts,
    files,
    files_of_texts,
)
from benethos_officina_server.data.storage.tables.threads import runs, threads
from benethos_officina_server.shared.files import GivenFile
from benethos_officina_server.shared.users import NOBODY

_WAITS = files.c.project_id.is_(None) & files.c.chat_id.is_(None)
_FILES = select(
    files.c.id,
    files.c.name,
    files.c.size,
    files.c.version,
    files.c.saved_at,
    files_of_texts.c.run_id,
    runs.c.place.label("run_place"),
    # A file that is back under that name has no other one to be known by.
    func.nullif(files_of_texts.c.named_before, files.c.name).label("named_before"),
    files.c.by_id,
    # In a project it is private to nobody.
    case(
        (_WAITS, func.coalesce(files.c.by_id, NOBODY)),
        (
            files.c.chat_id.is_not(None),
            func.coalesce(threads.c.opened_by_id, NOBODY),
        ),
    ).label("private_to"),
).select_from(
    files.outerjoin(files_of_texts, files_of_texts.c.file_id == files.c.id)
    .outerjoin(runs, runs.c.id == files_of_texts.c.run_id)
    .outerjoin(threads, threads.c.id == files.c.chat_id)
)


class GivenFileTable:
    """The files of the texts, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, file: GivenFile, content: bytes) -> None:
        """Store a file that waits for its text."""
        await self._connection.execute(
            insert(files).values(
                id=file.id,
                name=file.name,
                size=file.size,
                saved_at=file.saved_at,
                belongs_to=FileSide.ATTACHMENTS,
                by_id=file.by_id,
            )
        )
        for number, start in enumerate(range(0, max(len(content), 1), FILE_PART), 1):
            part = content[start : start + FILE_PART]
            await self._connection.execute(
                insert(file_parts).values(file_id=file.id, number=number, content=part)
            )

    async def one(self, file_id: UUID) -> GivenFile | None:
        """Return a file by its id, whether it waits or not. A removed one is gone."""
        found = await self._all(files.c.id == file_id)
        return found[0] if found else None

    async def lock_waiting(self, file_id: UUID) -> GivenFile | None:
        """Return a file that waits. No other text takes it until the end."""
        await self._connection.execute(
            select(files.c.id).where(files.c.id == file_id).with_for_update()
        )
        found = await self._all((files.c.id == file_id) & _WAITS)
        return found[0] if found else None

    async def of_thread(self, thread_id: UUID) -> Sequence[GivenFile]:
        """Return the files at the texts of a chat or a thread, in their order."""
        return await self._all(
            files_of_texts.c.run_id.in_(
                select(runs.c.id).where(runs.c.thread_id == thread_id)
            )
        )

    async def in_chat(
        self, chat_id: UUID, name: str | None = None
    ) -> Sequence[GivenFile]:
        """Return the files of a chat, or the one with a name."""
        which = files.c.chat_id == chat_id
        return await self._all(
            which if name is None else which & (files.c.name == name)
        )

    async def names_in_chat(self, chat_id: UUID) -> set[str]:
        rows = await self._connection.scalars(
            select(files.c.name).where(files.c.chat_id == chat_id)
        )
        return set(rows)

    async def size_in_chat(self, chat_id: UUID) -> int:
        """Return the bytes of the files of a chat."""
        return await self._size(files.c.chat_id == chat_id)

    async def size_waiting(self, by: UUID | None) -> int:
        """Return the bytes of the files of a user that wait.

        Without one it is those that nobody is known to have sent.
        """
        # ``None`` becomes ``IS NULL``.
        return await self._size(_WAITS & (files.c.by_id == by))

    async def _size(self, of: ColumnElement[bool]) -> int:
        size = await self._connection.scalar(select(func.sum(files.c.size)).where(of))
        return int(size or 0)

    async def give(
        self,
        file_id: UUID,
        name: str,
        *,
        project_id: UUID | None = None,
        chat_id: UUID | None = None,
    ) -> None:
        """Give a file its place, in a project or in a chat, and the name there."""
        await self._connection.execute(
            update(files)
            .where(files.c.id == file_id)
            .values(
                project_id=project_id,
                chat_id=chat_id,
                name=name,
                version=1,
                saved_at=func.clock_timestamp(),
            )
        )

    async def put_at_text(
        self, file_id: UUID, run_id: UUID, place: int, named_before: str | None
    ) -> None:
        await self._connection.execute(
            insert(files_of_texts).values(
                file_id=file_id, run_id=run_id, place=place, named_before=named_before
            )
        )

    async def name_before(self, file_id: UUID, name: str) -> None:
        """Keep the name that a text knows a file by. The first one counts."""
        await self._connection.execute(
            update(files_of_texts)
            .where(files_of_texts.c.file_id == file_id)
            .where(files_of_texts.c.named_before.is_(None))
            .values(named_before=name)
        )

    async def name_before_of_removal(self, removal: UUID, name: str) -> None:
        """Keep the name that the texts know the files of a removal by."""
        gone = select(files.c.id).where(files.c.removal == removal)
        await self._connection.execute(
            update(files_of_texts)
            .where(files_of_texts.c.file_id.in_(gone))
            .where(files_of_texts.c.named_before.is_(None))
            .values(named_before=name)
        )

    async def remove_waiting(self, file_id: UUID) -> bool:
        """Remove a file that waits. Say whether there was one."""
        gone = await self._connection.execute(
            delete(files).where(files.c.id == file_id, _WAITS).returning(files.c.id)
        )
        return bool(gone.all())

    async def remove_older(self, than: timedelta) -> None:
        """Remove what no text named for so long."""
        await self._connection.execute(
            delete(files).where(_WAITS, files.c.saved_at <= func.now() - than)
        )

    async def _all(self, which: ColumnElement[bool]) -> Sequence[GivenFile]:
        rows = await self._connection.execute(
            _FILES.where(which, files.c.removed_at.is_(None)).order_by(
                runs.c.place, files_of_texts.c.place
            )
        )
        return [GivenFile(**row._mapping) for row in rows]

"""Read and write the files of the projects."""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Any, Final
from uuid import UUID, uuid4

from sqlalchemy import Select, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author, ThreadKind
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.files import (
    file_parts,
    file_removals,
    files,
)
from benethos_officina_server.data.storage.tables.threads import runs, threads
from benethos_officina_server.shared.files import NewFile, StoredFile

# What a file of a project says nothing of.
_NOT_TOLD: Final = {"chat_id", "removal"}
_FILES = (
    select(
        *by_key(*(one for one in files.c if one.key not in _NOT_TOLD)),
        runs.c.thread_id,
        runs.c.place,
        threads.c.title.label("thread"),
        # A file of a person has no thread.
        threads.c.kind.is_not_distinct_from(ThreadKind.CONSOLE).label("by_coordinator"),
        named(files.c.by_id, "by_user"),
    )
    .outerjoin(runs, runs.c.id == files.c.run_id)
    .outerjoin(threads, threads.c.id == runs.c.thread_id)
)
# Whether a file is one of its project: all its parts are there, and nobody removed it.
_IS_THERE = files.c.version.is_not(None) & files.c.removal.is_(None)


class FileTable:
    """The files, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def begin(self, new: NewFile) -> bool:
        """Store a file whose parts follow. Return ``False`` when its id is known."""
        added = await self._connection.scalar(
            insert_or_skip(files)
            .values(asdict(new))
            .on_conflict_do_nothing(index_elements=["id"])
            .returning(files.c.id)
        )
        return added is not None

    async def add_part(self, file_id: UUID, number: int, content: bytes) -> None:
        """Store a part. One that is there already stays."""
        await self._connection.execute(
            insert_or_skip(file_parts)
            .values(file_id=file_id, number=number, content=content)
            .on_conflict_do_nothing()
        )

    async def parts(self, file_id: UUID) -> int:
        """Return how many parts of a file are there."""
        found = await self._connection.scalar(
            select(func.count()).where(file_parts.c.file_id == file_id)
        )
        return int(found or 0)

    async def finish(self, file_id: UUID) -> int:
        """Give a file whose parts are all there the next version of its name.

        The project has to be locked.
        """
        same = files.alias()
        last = (
            select(func.coalesce(func.max(same.c.version), 0))
            .where(same.c.project_id == files.c.project_id)
            .where(same.c.name == files.c.name, same.c.removal.is_(None))
            .scalar_subquery()
        )
        rows = await self._connection.execute(
            update(files)
            .where(files.c.id == file_id)
            .values(version=last + 1, saved_at=func.clock_timestamp())
            .returning(files.c.version)
        )
        version: int = rows.scalar_one()
        return version

    async def put_in_list(self, new: NewFile, version: int) -> None:
        """Store a version of a file that lies elsewhere, in place of the same one."""
        await self._connection.execute(
            delete(files)
            .where(files.c.project_id == new.project_id, files.c.name == new.name)
            .where(files.c.version == version, files.c.removal.is_(None))
        )
        await self._connection.execute(
            insert(files).values(asdict(new) | {"version": version})
        )

    async def any(self, project_id: UUID) -> bool:
        """Say whether a project has a file, also when it was removed and is kept."""
        found = await self._connection.scalar(
            select(files.c.id)
            .where(files.c.project_id == project_id, files.c.version.is_not(None))
            .limit(1)
        )
        return found is not None

    async def one(self, file_id: UUID) -> StoredFile | None:
        """Return a file by its id, also when it was removed or parts are missing."""
        return await self._first(_FILES.where(files.c.id == file_id))

    async def version(
        self, project_id: UUID, name: str, version: int | None
    ) -> StoredFile | None:
        """Return a version of a file, or the newest one."""
        found = _FILES.where(files.c.project_id == project_id, files.c.name == name)
        if version is not None:
            found = found.where(files.c.version == version)
        return await self._first(
            found.where(_IS_THERE).order_by(files.c.version.desc()).limit(1)
        )

    async def other_case(self, project_id: UUID, name: str) -> str | None:
        """Return the file whose name differs from a new one in capital letters alone.

        There is none when a file has exactly this name.
        """
        found = set(
            await self._connection.scalars(
                select(files.c.name).where(
                    files.c.project_id == project_id,
                    func.lower(files.c.name) == func.lower(name),
                    _IS_THERE,
                )
            )
        )
        return None if name in found else min(found, default=None)

    async def was_removed(self, project_id: UUID, name: str) -> bool:
        """Say whether a file of this name was removed and is still kept."""
        found = await self._connection.scalar(
            select(files.c.id)
            .where(files.c.project_id == project_id, files.c.name == name)
            .where(files.c.removal.is_not(None))
            .limit(1)
        )
        return found is not None

    async def removed_versions(
        self, project_id: UUID, name: str | None, most: int
    ) -> dict[str, int]:
        """Return the newest removed version of names that are still kept.

        With a name it is that one alone. The name removed last comes first.
        """
        found = (
            select(files.c.name, func.max(files.c.version))
            .join(file_removals, file_removals.c.id == files.c.removal)
            .where(file_removals.c.project_id == project_id)
            .group_by(files.c.name)
            .order_by(func.max(file_removals.c.removed_at).desc())
            .limit(most)
        )
        if name is not None:
            found = found.where(files.c.name == name)
        rows = await self._connection.execute(found)
        return {one: version for one, version in rows}

    async def versions(self, project_id: UUID, name: str) -> list[StoredFile]:
        """Return every version of a file, the newest first."""
        return await self._all(
            _FILES.where(files.c.project_id == project_id, files.c.name == name)
            .where(_IS_THERE)
            .order_by(files.c.version.desc())
        )

    async def every_version(self, project_id: UUID) -> list[StoredFile]:
        """Return all versions in the order of the names, the newest of each first."""
        return await self._all(
            _FILES.where(files.c.project_id == project_id, _IS_THERE).order_by(
                files.c.name, files.c.version.desc()
            )
        )

    async def removed_together(self, removal: UUID) -> list[StoredFile]:
        """Return the versions of a file that went together, the newest first."""
        return await self._all(
            _FILES.where(files.c.removal == removal).order_by(files.c.version.desc())
        )

    async def of_threads(self, *thread_ids: UUID) -> list[StoredFile]:
        """Return what the runs of threads saved, in the order in which they did."""
        return await self._all(
            _FILES.where(runs.c.thread_id.in_(thread_ids), _IS_THERE).order_by(
                files.c.saved_at, files.c.name, files.c.version
            )
        )

    async def newest(self, project_id: UUID) -> list[StoredFile]:
        """Return the newest version of each file, in the order of the names."""
        return await self._all(
            _FILES.where(files.c.project_id == project_id, _IS_THERE)
            .ext(distinct_on(files.c.name))
            .order_by(files.c.name, files.c.version.desc())
        )

    async def part(self, file_id: UUID, number: int) -> bytes | None:
        found: bytes | None = await self._connection.scalar(
            select(file_parts.c.content).where(
                file_parts.c.file_id == file_id, file_parts.c.number == number
            )
        )
        return found

    async def size_of_all(self, project_id: UUID) -> int:
        """Return the bytes of all that is stored.

        Files whose parts follow count, and so do removed ones that are kept.
        """
        size = await self._connection.scalar(
            select(func.sum(files.c.size)).where(files.c.project_id == project_id)
        )
        return int(size or 0)

    async def remove(
        self, project_id: UUID, name: str, author: Author, by: UUID | None = None
    ) -> bool:
        """Remove a file with all its versions. Say whether there was one.

        ``by`` is the user, when a person does it. The project has to be locked.
        """
        if await self.version(project_id, name, None) is None:
            return False
        removal = uuid4()
        await self._connection.execute(
            insert(file_removals).values(
                id=removal,
                project_id=project_id,
                removed_by=author,
                removed_by_user_id=by,
            )
        )
        await self._connection.execute(
            update(files)
            .where(files.c.project_id == project_id, files.c.name == name)
            .where(_IS_THERE)
            .values(removal=removal)
        )
        return True

    async def remove_unfinished(self, project_id: UUID, older_than: timedelta) -> None:
        """Remove the files whose parts stopped to come."""
        await self._connection.execute(
            delete(files)
            .where(files.c.project_id == project_id, files.c.version.is_(None))
            .where(files.c.saved_at < func.now() - older_than)
        )

    async def _first(self, query: Select[*tuple[Any, ...]]) -> StoredFile | None:
        found = await self._all(query)
        return found[0] if found else None

    async def _all(self, query: Select[*tuple[Any, ...]]) -> list[StoredFile]:
        rows = await self._connection.execute(query)
        return [
            StoredFile(
                **{
                    **row._mapping,
                    "belongs_to": FileSide(row.belongs_to),
                    "by_user": user_in(row.by_user),
                }
            )
            for row in rows
        ]

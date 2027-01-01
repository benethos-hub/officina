"""Read and write the packed repositories of the projects."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.packs import LeftOut, SavePackPart
from benethos_officina_common.states import PackState
from benethos_officina_server.data.storage.tables.projects import (
    repository_pack_parts,
    repository_packs,
)
from benethos_officina_server.shared.packs import StoredPack

_PACKS = select(
    *(one for one in repository_packs.c if one.name != "published_at"),
)
_AT_WORK = repository_packs.c.state.in_((PackState.WAITING, PackState.PACKING))


class PackTable:
    """The packs, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def begin(self, pack_id: UUID, project_id: UUID) -> None:
        """Store a pack that waits, in place of the one before with its parts."""
        await self._connection.execute(
            delete(repository_packs).where(repository_packs.c.project_id == project_id)
        )
        await self._connection.execute(
            insert(repository_packs).values(
                id=pack_id,
                project_id=project_id,
                state=PackState.WAITING,
                attempt=0,
                left_out=[],
                more_left_out=0,
            )
        )

    async def of_project(
        self, project_id: UUID, kept_for: timedelta
    ) -> StoredPack | None:
        """Return the pack of a project. One that ended is there for some time alone."""
        return await self._first(
            _PACKS.where(repository_packs.c.project_id == project_id).where(
                _AT_WORK | (repository_packs.c.changed_at > func.now() - kept_for)
            )
        )

    async def lock(self, pack_id: UUID) -> StoredPack | None:
        """Return a pack and hold it until the end of the transaction."""
        return await self._first(
            _PACKS.where(repository_packs.c.id == pack_id).with_for_update()
        )

    async def unpublished(self) -> list[StoredPack]:
        """Return the packs that wait and that no worker was asked for yet."""
        return await self._all(
            _PACKS.where(repository_packs.c.state == PackState.WAITING)
            .where(repository_packs.c.published_at.is_(None))
            .order_by(repository_packs.c.asked_at)
        )

    async def mark_published(self, pack_id: UUID) -> None:
        await self._change(pack_id, published_at=func.clock_timestamp())

    async def take(self, pack_id: UUID, attempt: int) -> None:
        """Note which attempt counts. What an earlier one brought goes."""
        await self._connection.execute(
            delete(repository_pack_parts).where(
                repository_pack_parts.c.pack_id == pack_id
            )
        )
        await self._change(
            pack_id,
            state=PackState.PACKING,
            attempt=attempt,
            changed_at=func.clock_timestamp(),
            commit=None,
        )

    async def describe(self, part: SavePackPart) -> None:
        """Store what is packed."""
        await self._change(
            part.pack,
            commit=part.commit,
            committed_at=part.committed_at,
            branch=part.branch,
            size=part.size,
            left_out=[one.model_dump() for one in part.left_out],
            more_left_out=part.more_left_out,
        )

    async def add_part(self, pack_id: UUID, number: int, content: bytes) -> None:
        """Store a part. One that is there already stays."""
        await self._connection.execute(
            insert_or_skip(repository_pack_parts)
            .values(pack_id=pack_id, number=number, content=content)
            .on_conflict_do_nothing()
        )
        await self._change(pack_id, changed_at=func.clock_timestamp())

    async def parts(self, pack_id: UUID) -> int:
        """Return how many parts are there."""
        found = await self._connection.scalar(
            select(func.count()).where(repository_pack_parts.c.pack_id == pack_id)
        )
        return int(found or 0)

    async def part(self, pack_id: UUID, number: int) -> bytes | None:
        found: bytes | None = await self._connection.scalar(
            select(repository_pack_parts.c.content)
            .where(repository_pack_parts.c.pack_id == pack_id)
            .where(repository_pack_parts.c.number == number)
        )
        return found

    async def finish(self, pack_id: UUID) -> None:
        await self._change(
            pack_id, state=PackState.READY, changed_at=func.clock_timestamp()
        )

    async def fail(self, pack_id: UUID, reason: str) -> None:
        """Give a pack up. Its parts go."""
        await self._connection.execute(
            delete(repository_pack_parts).where(
                repository_pack_parts.c.pack_id == pack_id
            )
        )
        await self._change(
            pack_id,
            state=PackState.FAILED,
            reason=reason,
            changed_at=func.clock_timestamp(),
        )

    async def asked_before(self, age: timedelta) -> list[StoredPack]:
        """Return the packs at work that were asked for so long ago, and hold them."""
        return await self._all(
            _PACKS.where(_AT_WORK, repository_packs.c.asked_at < func.now() - age)
            .order_by(repository_packs.c.id)
            .with_for_update()
        )

    async def silent_for(self, age: timedelta) -> list[StoredPack]:
        """Return the packs of which no worker was heard for so long, and hold them."""
        return await self._all(
            _PACKS.where(repository_packs.c.state == PackState.PACKING)
            .where(repository_packs.c.changed_at < func.now() - age)
            .order_by(repository_packs.c.id)
            .with_for_update()
        )

    async def begin_anew(self, pack_id: UUID, new_id: UUID) -> None:
        """Let a pack wait again under another id. Its parts go."""
        await self._connection.execute(
            delete(repository_pack_parts).where(
                repository_pack_parts.c.pack_id == pack_id
            )
        )
        await self._change(
            pack_id,
            id=new_id,
            state=PackState.WAITING,
            attempt=0,
            published_at=None,
            changed_at=func.clock_timestamp(),
        )

    async def delete_ended(self, age: timedelta) -> list[UUID]:
        """Delete what ended so long ago, and return the projects that it was of."""
        gone = await self._connection.scalars(
            delete(repository_packs)
            .where(~_AT_WORK, repository_packs.c.changed_at < func.now() - age)
            .returning(repository_packs.c.project_id)
        )
        return list(gone)

    async def _change(self, pack_id: UUID, **fields: Any) -> None:
        await self._connection.execute(
            update(repository_packs)
            .where(repository_packs.c.id == pack_id)
            .values(**fields)
        )

    async def _first(self, query: Select[Any]) -> StoredPack | None:
        found = await self._all(query)
        return found[0] if found else None

    async def _all(self, query: Select[Any]) -> list[StoredPack]:
        rows = await self._connection.execute(query)
        return [
            StoredPack(
                **{
                    **row._mapping,
                    "state": PackState(row.state),
                    "left_out": tuple(LeftOut(**one) for one in row.left_out),
                }
            )
            for row in rows
        ]

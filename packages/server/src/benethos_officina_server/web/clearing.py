"""The requests about the archives of the memory."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI

from benethos_officina_common.points import ClearArchive, Clearing, MemoryArchive
from benethos_officina_server.domain.memory import clearing
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.entries import refuse_with_reason
from benethos_officina_server.web.origin import refuse_other_sites


def add_clearing_routes(
    app: FastAPI, stories: PointStories, memory: MemoryByPerson
) -> None:
    """Add the requests that say what the archives hold and that clear them."""

    async def archive_of(project_id: UUID) -> MemoryArchive:
        with refuse_with_reason():
            archive = await stories.archive(project_id)
        return MemoryArchive(
            points=archive.points,
            size=archive.size,
            limit=archive.limit,
            full=archive.full,
            unreferenced=_sent(archive.unreferenced),
            with_originals=_sent(archive.with_originals),
        )

    @app.get(
        "/api/projects/{project_id}/memory/archive",
        responses={404: {"description": "Unknown project"}},
    )
    async def read_memory_archive(project_id: UUID) -> MemoryArchive:
        """Say how full the archives of a project are, and what a clearing removes."""
        return await archive_of(project_id)

    @app.post(
        "/api/projects/{project_id}/memory/archive/clearing",
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown project"},
            409: {"description": "Something else would be removed by now"},
        },
    )
    async def clear_memory_archive(
        project_id: UUID, wanted: ClearArchive, by: By
    ) -> MemoryArchive:
        """Remove points from the archives of a project. It cannot be undone.

        `seen` comes from the request that says what would go. When that is not the same
        any more, nothing is removed.
        """
        with refuse_with_reason():
            await memory.clear(project_id, wanted.what, wanted.seen, by=by)
        return await archive_of(project_id)


def _sent(one: clearing.Clearing) -> Clearing:
    return Clearing(
        points=len(one.numbers),
        size=one.size,
        lose_original=len(one.lose_original),
        seen=one.seen,
    )

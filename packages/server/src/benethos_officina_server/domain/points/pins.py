"""Pinned entries come with every task. They share a limit of characters."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from typing import Any
from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.points.lines import of_entry, origin_in
from benethos_officina_server.shared.memory import Point


async def characters(data: Transaction, entries: Collection[Point]) -> int:
    """Count what an agent gets for these entries, each on a line of its own."""
    ids = {one.found_by for one in entries if one.found_by is not None}
    origins = await data.points.origins(ids)
    return sum(len(of_entry(one, origin_in(origins, one))) + 1 for one in entries)


async def pinned_in(data: Transaction, project_id: UUID) -> list[Point]:
    """Return the pinned entries of a project."""
    entries = await data.points.in_use(project_id=project_id)
    return [one for one in entries if one.pinned]


async def characters_over(
    data: Transaction, entry: Point, **new: Any
) -> tuple[int, int] | None:
    """Say how many characters the pinned entries had, and how many they may have.

    ``entry`` counts as pinned, with fields as they are to be. Nothing comes back when
    all of them fit.
    """
    project = None
    if entry.project_id is not None:
        project = await data.projects.one(entry.project_id)
    if project is None:
        raise LookupError(f"point {entry.id} belongs to no project")
    others = [one for one in await pinned_in(data, project.id) if one.id != entry.id]
    count = await characters(data, [*others, replace(entry, **new)])
    return None if count <= project.pinned_size else (count, project.pinned_size)

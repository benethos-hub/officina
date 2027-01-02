"""Read and write the projects."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import UUID

from psycopg.errors import UniqueViolation
from sqlalchemy import (
    ColumnElement,
    Row,
    and_,
    case,
    exists,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.console import MemoryMode, Mode
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.members import accesses_to
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.project_access import (
    in_readable,
    is_readable,
)
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.members import project_members
from benethos_officina_server.data.storage.tables.projects import (
    project_credentials,
    projects,
)
from benethos_officina_server.data.storage.tables.threads import runs, threads
from benethos_officina_server.shared.projects import NewProject, Project

# A project and whether a credential for its remote is stored. The credential itself is
# never read with it.
PROJECTS = select(
    *by_key(*projects.c),
    named(projects.c.owner_id, "owner"),
    accesses_to(project_members, projects.c.id, "accesses"),
    exists()
    .where(project_credentials.c.project_id == projects.c.id)
    .label("has_credential"),
    select(named(project_credentials.c.set_by_user_id, "by_user"))
    .where(project_credentials.c.project_id == projects.c.id)
    .correlate(projects)
    .scalar_subquery()
    .label("credential_by_user"),
)


def moves_start() -> ColumnElement[bool]:
    """Say whether a confirmed result moves the branch that threads start from.

    It says for a query what ``moves_start`` in ``domain/bringing_in.py`` says of a
    project.
    """
    return and_(
        projects.c.repository.is_not(None),
        projects.c.remote.is_(None),
    )


def server_for_requests() -> ColumnElement[str | None]:
    """Name the product at which a confirmed result becomes a request to merge.

    It says for a query what ``server_for_requests`` in ``domain/bringing_in.py`` says
    of a project.
    """
    there = and_(projects.c.repository.is_not(None), projects.c.remote.is_not(None))
    return case((there, projects.c.git_server))


class ProjectTable:
    """The projects, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, project: NewProject) -> bool:
        """Store a project. Return ``False`` when its owner has one of that name."""
        added = await self._connection.scalar(
            insert_or_skip(projects)
            .values(_as_stored(asdict(project)))
            .on_conflict_do_nothing(
                index_elements=[projects.c.owner_id, projects.c.name],
                index_where=projects.c.archived_at.is_(None),
            )
            .returning(projects.c.id)
        )
        return added is not None

    async def every(self, *, by: UUID, archived: bool) -> list[Project]:
        """Return the projects that a user reads, in the order of the names.

        ``archived`` says whether those in the archive are among them.
        """
        query = PROJECTS.where(in_readable(by, projects.c.id))
        query = query.order_by(projects.c.name, projects.c.created_at)
        if not archived:
            query = query.where(projects.c.archived_at.is_(None))
        rows = await self._connection.execute(query)
        return [project_of(row) for row in rows]

    async def one(self, project_id: UUID) -> Project | None:
        return await self._one(project_id, lock=False)

    async def is_read_by(self, project_id: UUID, by: UUID) -> bool:
        """Say whether a user reads a project. One that is not there is read by none."""
        return await is_readable(self._connection, by, project_id)

    async def of_run(self, run_id: UUID) -> Project | None:
        """Return the project of a run, or ``None`` when it has none."""
        rows = await self._connection.execute(
            PROJECTS.join(threads, threads.c.project_id == projects.c.id)
            .join(runs, runs.c.thread_id == threads.c.id)
            .where(runs.c.id == run_id)
        )
        row = rows.one_or_none()
        return None if row is None else project_of(row)

    async def lock(self, project_id: UUID) -> Project | None:
        """Return a project and hold back other writers of it until the end."""
        return await self._one(project_id, lock=True)

    async def _one(self, project_id: UUID, *, lock: bool) -> Project | None:
        if lock:
            # A query that waits for the lock sees other tables as they were before.
            await self._connection.execute(
                select(projects.c.id)
                .where(projects.c.id == project_id)
                .with_for_update()
            )
        rows = await self._connection.execute(
            PROJECTS.where(projects.c.id == project_id)
        )
        row = rows.one_or_none()
        return None if row is None else project_of(row)

    async def lock_of_owner(self, user_id: UUID) -> list[Project]:
        """Return the projects of a user and hold back other writers of them.

        Those in the archive are among them. They are locked in one order.
        """
        of_user = projects.c.owner_id == user_id
        await self._connection.execute(
            select(projects.c.id)
            .where(of_user)
            .order_by(projects.c.id)
            .with_for_update()
        )
        rows = await self._connection.execute(
            PROJECTS.where(of_user).order_by(projects.c.id)
        )
        return [project_of(row) for row in rows]

    async def count_by_owner(self) -> dict[UUID, int]:
        """Say how many projects each user owns, those in the archive included."""
        rows = await self._connection.execute(
            select(projects.c.owner_id, func.count()).group_by(projects.c.owner_id)
        )
        return {owner_id: count for owner_id, count in rows}

    async def change(self, project_id: UUID, fields: dict[str, Any]) -> None:
        await self._connection.execute(
            update(projects)
            .where(projects.c.id == project_id)
            .values(_as_stored(fields))
        )

    async def give(self, project_id: UUID, to: UUID, name: str) -> bool:
        """Let a user own a project under a name.

        Return ``False`` and change nothing when that user has another one with it. Only
        the database can say so, since another project can come to the user meanwhile.
        """
        try:
            async with self._connection.begin_nested():
                await self.change(project_id, {"owner_id": to, "name": name})
        except IntegrityError as error:
            if isinstance(error.orig, UniqueViolation):
                return False
            raise
        return True

    async def archive(self, project_id: UUID) -> None:
        await self.change(project_id, {"archived_at": func.clock_timestamp()})

    async def take_back(self, project_id: UUID, name: str) -> bool:
        """Take a project out of the archive under a name.

        Return ``False`` when its owner has another one with it. The transaction is of
        no use then.
        """
        try:
            await self.change(project_id, {"archived_at": None, "name": name})
        except IntegrityError:
            return False
        return True


def _as_stored(fields: dict[str, Any]) -> dict[str, Any]:
    """Return fields of a project as its columns hold them."""
    return fields | {"skills": None} if fields.get("skills") == "all" else fields


def project_of(row: Row[*tuple[Any, ...]]) -> Project:
    """Make a project of a row that holds its columns, and maybe others."""
    names = [*projects.c.keys(), "has_credential"]
    fields: dict[str, Any] = {
        **{name: row._mapping[name] for name in names},
        "owner": user_in(row.owner),
        "accesses": {
            UUID(user_id): Access(access)
            for user_id, access in (row.accesses or {}).items()
        },
        "credential_by_user": user_in(row.credential_by_user),
        "papers": tuple(row.papers),
        "results": Mode(row.results),
        "questions": Mode(row.questions),
        "memory": MemoryMode(row.memory),
        "git_server": None if row.git_server is None else GitServer(row.git_server),
        "links": tuple(row.links),
        "skills": "all" if row.skills is None else tuple(row.skills),
    }
    return Project(**fields)

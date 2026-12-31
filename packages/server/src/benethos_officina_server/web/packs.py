"""The requests for the repository of a project, packed for a person."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.projects import LeftOut, RepositoryPack
from benethos_officina_common.states import PackState
from benethos_officina_server.domain.projects.packs import (
    PackRefusedError,
    RepositoryPacks,
    StoredPack,
    gone_at,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.projects import UNKNOWN_PROJECT, unknown_project


def add_pack_routes(app: FastAPI, packs: RepositoryPacks) -> None:
    """Add the requests that ask for a pack and tell how it stands."""

    @app.post(
        "/api/projects/{project_id}/repository-pack",
        status_code=202,
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT
        | {409: {"description": "There is no repository that can be packed"}},
    )
    async def ask_for_pack(project_id: UUID, by: By) -> RepositoryPack:
        """Ask a worker to pack the repository of a project.

        It holds the files at which a new thread would start, without their history. One
        that waits or is made already stays. One that ended is replaced.
        """
        with _said_to_a_person():
            return _sent(await packs.ask(project_id, by=by))

    @app.get("/api/projects/{project_id}/repository-pack", responses=UNKNOWN_PROJECT)
    async def read_pack(project_id: UUID) -> RepositoryPack | None:
        """Tell how it stands with the pack, or `null` when there is none.

        The archive of the project holds its files in the folder `repository` when it is
        ready.
        """
        with _said_to_a_person():
            pack = await packs.of_project(project_id)
        return None if pack is None else _sent(pack)


@contextmanager
def _said_to_a_person() -> Iterator[None]:
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except PackRefusedError as error:
        raise HTTPException(409, str(error)) from None


def _sent(pack: StoredPack) -> RepositoryPack:
    ready = pack.state == PackState.READY
    left_out = [LeftOut(path=one.path, what=one.what) for one in pack.left_out]
    return RepositoryPack(
        state=pack.state,
        asked_at=pack.asked_at,
        changed_at=pack.changed_at,
        commit=pack.commit if ready else None,
        committed_at=pack.committed_at if ready else None,
        branch=pack.branch if ready else None,
        size=pack.size if ready else None,
        left_out=left_out if ready else [],
        more_left_out=pack.more_left_out if ready else 0,
        reason=pack.reason,
        gone_at=gone_at(pack),
    )

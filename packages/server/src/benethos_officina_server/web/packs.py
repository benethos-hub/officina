"""The requests for the repository of a project, packed for a person."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse

from benethos_officina_common.messaging.files import kind_of
from benethos_officina_common.messaging.packs import WantedState as Wanted
from benethos_officina_common.projects import (
    LeftOut,
    RepositoryFile,
    RepositoryFolder,
    RepositoryPack,
    StatesToChoose,
    WantedState,
)
from benethos_officina_common.states import PackState
from benethos_officina_common.texts import Commit
from benethos_officina_server.domain.projects.packs import (
    PackGoneError,
    PackRefusedError,
    RepositoryPacks,
    StoredPack,
    gone_at,
)
from benethos_officina_server.domain.projects.projects import (
    Projects,
    UnknownProjectError,
)
from benethos_officina_server.domain.projects.repository_files import (
    Folder,
    UnknownPathError,
    file_of,
    folder_of,
    whole,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.files import BYTES, handed_out
from benethos_officina_server.web.refusals import UNKNOWN_PROJECT, unknown_project

# Linux takes no longer path, counted in bytes.
_LONGEST_PATH = 4096
ZIP = "application/zip"
BYTES_OF_ZIP = {ZIP: {"schema": {"type": "string", "format": "binary"}}}
_UNKNOWN_PATH: dict[int | str, dict[str, Any]] = {
    404: {"description": "Unknown project, or the pack has no such folder or file"}
}


def add_pack_routes(app: FastAPI, projects: Projects, packs: RepositoryPacks) -> None:
    """Add the requests that ask for a pack, tell how it stands and look into it."""

    @app.post(
        "/api/projects/{project_id}/repository-pack",
        status_code=202,
        responses=UNKNOWN_PROJECT
        | {
            409: {
                "description": "There is no repository that can be packed, no such"
                " branch or tag in the list, or another state is being packed"
            }
        },
    )
    async def ask_for_pack(
        project_id: UUID, by: By, wanted: WantedState | None = None
    ) -> RepositoryPack:
        """Ask a worker to pack the repository of a project.

        It holds the files of a branch, a tag or a commit, without their history. A
        branch and a tag have to stand in `states` of the pack before. Without a body it
        is the state at which a new thread would start.

        One that waits or is made already stays. For another state the answer is 409
        then. One that ended is replaced.
        """
        state = None
        if wanted is not None:
            state = Wanted(kind=wanted.kind, name=wanted.name)
        with _said_to_a_person():
            return _sent(await packs.ask(project_id, state, by=by))

    @app.get("/api/projects/{project_id}/repository-pack", responses=UNKNOWN_PROJECT)
    async def read_pack(project_id: UUID) -> RepositoryPack | None:
        """Tell how it stands with the pack, or `null` when there is none.

        The archive of the project holds its files in the folder `repository` when it is
        ready.
        """
        with _said_to_a_person():
            pack = await packs.of_project(project_id)
        return None if pack is None else _sent(pack)

    @app.get(
        "/api/projects/{project_id}/repository-pack/folder", responses=_UNKNOWN_PATH
    )
    async def read_folder(
        project_id: UUID, path: Annotated[str, Query(max_length=_LONGEST_PATH)] = ""
    ) -> RepositoryFolder | None:
        """Tell what lies in a folder of the repository, or `null` without a ready pack.

        `path` leads there from the top, which is the folder without a path. At most
        1000 entries are named, the folders first.
        """
        with _said_to_a_person():
            folder = await folder_of(packs, project_id, path)
        return None if folder is None else _folder_sent(folder, path)

    @app.get(
        "/api/projects/{project_id}/repository-pack/file",
        response_class=StreamingResponse,
        responses=_UNKNOWN_PATH | {200: {"content": BYTES}},
    )
    async def load_file_of_repository(
        project_id: UUID,
        path: Annotated[str, Query(min_length=1, max_length=_LONGEST_PATH)],
        commit: Commit,
    ) -> StreamingResponse:
        """Hand out a file of the repository as a download.

        `commit` is the one that the folder names. When another one is packed by now,
        the answer is 404. A link is not handed out. A picture comes with its media
        type, so that a page can show it. Any other file comes as plain bytes.
        """
        with _said_to_a_person():
            file = await file_of(packs, project_id, path, commit)
        return handed_out(path.rpartition("/")[2], file.size, file.content)

    @app.get(
        "/api/projects/{project_id}/repository-pack/content",
        response_class=StreamingResponse,
        responses={
            200: {"content": BYTES_OF_ZIP},
            404: {"description": "Unknown project, or no pack of this commit is ready"},
        },
    )
    async def load_pack(project_id: UUID, commit: Commit) -> StreamingResponse:
        """Hand out the files of the repository as a ZIP archive.

        `commit` is the one that the pack names. When another one is packed by now, the
        answer is 404.
        """
        with _said_to_a_person():
            project = await projects.one(project_id)
            pack, archive = await whole(packs, project_id, commit)
        name = _name_of_archive(project.name, pack)
        return handed_out(name, archive.size, archive.content, ZIP)


def _name_of_archive(project: str, pack: StoredPack) -> str:
    """Name an archive after the project, the branch or the tag, and the commit."""
    state = pack.branch
    if pack.wanted is not None and pack.wanted.kind == "tag":
        state = pack.wanted.name
    # A slash would lead into a folder.
    parts = [project, (state or "").replace("/", "-"), (pack.commit or "")[:7]]
    return f"{'-'.join(filter(None, parts))}.zip"


@contextmanager
def _said_to_a_person() -> Iterator[None]:
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except PackGoneError:
        raise HTTPException(404, "No pack of this commit is ready.") from None
    except UnknownPathError:
        raise HTTPException(
            404, "The pack of the repository has no such folder or file."
        ) from None
    except PackRefusedError as error:
        raise HTTPException(409, str(error)) from None


def _folder_sent(folder: Folder, path: str) -> RepositoryFolder:
    pack = folder.pack
    return RepositoryFolder.model_validate(
        {
            "commit": pack.commit,
            "committed_at": pack.committed_at,
            "branch": pack.branch,
            "path": path,
            "folders": folder.folders,
            "files": [
                RepositoryFile(
                    name=one.name, kind=kind_of(one.name), size=one.size, link=one.link
                )
                for one in folder.files
            ],
            "more": folder.more,
        }
    )


def _sent(pack: StoredPack) -> RepositoryPack:
    ready = pack.state == PackState.READY
    left_out = [LeftOut(path=one.path, what=one.what) for one in pack.left_out]
    return RepositoryPack(
        state=pack.state,
        asked_at=pack.asked_at,
        changed_at=pack.changed_at,
        wanted=_wanted_sent(pack),
        states=_states_sent(pack),
        commit=pack.commit if ready else None,
        committed_at=pack.committed_at if ready else None,
        branch=pack.branch if ready else None,
        size=pack.size if ready else None,
        left_out=left_out if ready else [],
        more_left_out=pack.more_left_out if ready else 0,
        reason=pack.reason,
        gone_at=gone_at(pack),
    )


def _wanted_sent(pack: StoredPack) -> WantedState | None:
    wanted = pack.wanted
    return None if wanted is None else WantedState(kind=wanted.kind, name=wanted.name)


def _states_sent(pack: StoredPack) -> StatesToChoose | None:
    if pack.states is None or pack.states_at is None:
        return None
    return StatesToChoose.model_validate(
        pack.states.model_dump() | {"told_at": pack.states_at}
    )

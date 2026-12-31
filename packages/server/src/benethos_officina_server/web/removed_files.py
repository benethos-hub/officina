"""The requests for the removed files of a project."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Query

from benethos_officina_common import lists
from benethos_officina_common.messaging.files import FileSide, kind_of
from benethos_officina_common.projects import FileReturn, ProjectFile
from benethos_officina_common.texts import Name
from benethos_officina_server.domain.projects import removed_files
from benethos_officina_server.web.answers import file_sent, user_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.files import UNKNOWN_FILE, said_to_a_person
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.projects import UNKNOWN_PROJECT


def add_removed_file_routes(app: FastAPI, removed: removed_files.RemovedFiles) -> None:
    """Add the requests that list removed files, bring them back and delete them."""

    @app.get("/api/projects/{project_id}/removed-files", responses=UNKNOWN_PROJECT)
    async def page_removed_files(
        project_id: UUID,
        belongs_to: FileSide | None = None,
        text: Annotated[Name, Query()] = "",
        skip: Annotated[int, Query(ge=0)] = 0,
        most: lists.FilesInPage = 20,
    ) -> lists.RemovedFilePage:
        """List the removed files that can come back, the one removed last first.

        `belongs_to` leaves those of one side. `text` holds words, and each of them
        stands in the name. `skip` says how many files to pass over.
        """
        with said_to_a_person():
            page = await removed.page(
                project_id, belongs_to, text, skip=skip, most=most
            )
        return lists.RemovedFilePage(
            files=[_sent(one) for one in page.files], more=page.more, total=page.total
        )

    @app.post(
        "/api/projects/{project_id}/removed-files/{removed_id}/bring-back",
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_FILE
        | {409: {"description": "The name is taken, or it cannot change on a disk"}},
    )
    async def bring_file_back(
        project_id: UUID, removed_id: UUID, by: By, back: FileReturn | None = None
    ) -> ProjectFile:
        """Bring a removed file back with all its versions, and return the newest.

        A `name` in the body is its new one. Without it the file gets its old name.
        """
        name = None if back is None else back.name
        with said_to_a_person():
            return file_sent(
                await removed.bring_back(project_id, removed_id, name, by=by)
            )

    @app.delete(
        "/api/projects/{project_id}/removed-files/{removed_id}",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_FILE,
    )
    async def delete_for_good(project_id: UUID, removed_id: UUID, by: By) -> None:
        """Delete a removed file for good. Nobody can bring it back then."""
        with said_to_a_person():
            await removed.delete(project_id, removed_id, by=by)


def _sent(file: removed_files.RemovedFile) -> lists.RemovedFile:
    return lists.RemovedFile(
        id=file.id,
        name=file.name,
        kind=kind_of(file.name),
        belongs_to=file.belongs_to,
        size=file.size,
        versions=file.versions,
        removed_at=file.removed_at,
        removed_by=file.removed_by,
        removed_by_user=user_sent(file.removed_by_user),
        gone_at=removed_files.gone_at(file),
        name_taken=file.name_taken,
    )

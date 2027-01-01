"""The requests that are about the files of a project."""

from __future__ import annotations

from collections.abc import AsyncIterator
from urllib.parse import quote, urlencode
from uuid import UUID

from pydantic import TypeAdapter

from benethos_officina_client.connection import Connection, body_of, read
from benethos_officina_common.lists import FilePage, RemovedFilePage
from benethos_officina_common.messaging.files import FileGroup, FileSide
from benethos_officina_common.projects import (
    FileReturn,
    ProjectFile,
    RepositoryFolder,
    RepositoryPack,
    WantedState,
)
from benethos_officina_common.runs import FileTaken
from benethos_officina_common.states import FileOrder

_FILES = TypeAdapter(list[ProjectFile])
_PACK: TypeAdapter[RepositoryPack | None] = TypeAdapter(RepositoryPack | None)
_FOLDER: TypeAdapter[RepositoryFolder | None] = TypeAdapter(RepositoryFolder | None)


class FileRequests(Connection):
    """Reads, saves and removes the files of a project."""

    async def files(self, project_id: UUID) -> list[ProjectFile]:
        """Return the newest version of each file, in the order of their names."""
        path = f"/api/projects/{project_id}/files"
        return read(_FILES, await self._ask("GET", path))

    async def attachments(
        self,
        project_id: UUID,
        *,
        text: str = "",
        group: FileGroup | None = None,
        order: FileOrder = FileOrder.NEWEST,
        skip: int = 0,
        most: int = 20,
    ) -> FilePage:
        """Return attachments of a project, each one in its newest version.

        Each word of ``text`` stands in the name. ``skip`` files are passed over.
        """
        path = f"/api/projects/{project_id}/attachments"
        return await self._page_of_files(path, text, group, order, skip, most)

    async def results(
        self,
        project_id: UUID,
        *,
        text: str = "",
        group: FileGroup | None = None,
        order: FileOrder = FileOrder.NEWEST,
        skip: int = 0,
        most: int = 20,
    ) -> FilePage:
        """Return results of a project, each one in its newest version.

        Each word of ``text`` stands in the name, or in the title of the thread that
        saved this version. ``skip`` files are passed over.
        """
        path = f"/api/projects/{project_id}/results"
        return await self._page_of_files(path, text, group, order, skip, most)

    async def _page_of_files(
        self,
        path: str,
        text: str,
        group: FileGroup | None,
        order: FileOrder,
        skip: int,
        most: int,
    ) -> FilePage:
        query: dict[str, str | int] = {"text": text, "order": order.value}
        query |= {"skip": skip, "most": most}
        query |= {} if group is None else {"group": group.value}
        return read(FilePage, await self._ask("GET", path, None, **query))

    async def save_file(
        self,
        project_id: UUID,
        name: str,
        content: bytes,
        side: FileSide = FileSide.ATTACHMENTS,
    ) -> ProjectFile:
        """Save a file. A name that exists gets a new version.

        A new name is an attachment. A result of an agent gets a new version when
        ``side`` says so.
        """
        path = _file(project_id, name)
        kind = "application/octet-stream"
        return read(
            ProjectFile,
            await self._send("POST", path, content, kind, {"belongs_to": side}),
        )

    async def send_file(self, name: str, content: bytes) -> FileTaken:
        """Send a file that goes along with a text that comes next.

        The text names its id. Without a text the server removes it after a day.
        """
        path = f"/api/files/{quote(name, safe='')}"
        kind = "application/octet-stream"
        return read(FileTaken, await self._send("POST", path, content, kind, {}))

    async def drop_file(self, file_id: UUID) -> None:
        """Remove a file that waits for its text."""
        await self._ask("DELETE", f"/api/files/{file_id}")

    async def load_file_of_text(self, file_id: UUID) -> bytes:
        """Return the content of a file by its id."""
        return await self._ask("GET", f"/api/files/{file_id}/content")

    async def versions_of_file(self, project_id: UUID, name: str) -> list[ProjectFile]:
        """Return the versions of a file, the newest first."""
        return read(_FILES, await self._ask("GET", _file(project_id, name)))

    async def load_file(
        self, project_id: UUID, name: str, version: int | None = None
    ) -> bytes:
        """Return the content of a file, of the newest version unless one is named."""
        query = {} if version is None else {"version": version}
        return await self._ask("GET", f"{_file(project_id, name)}/content", **query)

    async def remove_file(self, project_id: UUID, name: str) -> None:
        """Remove a file with all its versions. For some time it can come back."""
        await self._ask("DELETE", _file(project_id, name))

    async def removed_files(
        self,
        project_id: UUID,
        side: FileSide | None = None,
        *,
        text: str = "",
        skip: int = 0,
        most: int = 20,
    ) -> RemovedFilePage:
        """Return the removed files that can come back, the one removed last first.

        Without ``side`` they are those of both. Each word of ``text`` stands in the
        name. ``skip`` files are passed over.
        """
        query: dict[str, str | int] = {"text": text, "skip": skip, "most": most}
        query |= {} if side is None else {"belongs_to": side.value}
        path = f"/api/projects/{project_id}/removed-files"
        return read(RemovedFilePage, await self._ask("GET", path, None, **query))

    async def bring_file_back(
        self, project_id: UUID, removed_id: UUID, name: str | None = None
    ) -> ProjectFile:
        """Bring a removed file back. It needs a ``name`` when its own is taken."""
        path = f"/api/projects/{project_id}/removed-files/{removed_id}/bring-back"
        body = body_of(FileReturn, name=name)
        return read(ProjectFile, await self._ask("POST", path, body))

    async def delete_file_for_good(self, project_id: UUID, removed_id: UUID) -> None:
        """Delete a removed file. Nobody can bring it back then."""
        path = f"/api/projects/{project_id}/removed-files/{removed_id}"
        await self._ask("DELETE", path)

    async def ask_for_repository_pack(
        self, project_id: UUID, wanted: WantedState | None = None
    ) -> RepositoryPack:
        """Ask a worker to pack the repository. ``download_project`` has it then.

        ``wanted`` is a branch, a tag or a commit. Without it that is the state at which
        a new thread would start.
        """
        path = f"/api/projects/{project_id}/repository-pack"
        body = None if wanted is None else wanted.model_dump_json().encode()
        return read(RepositoryPack, await self._ask("POST", path, body))

    async def repository_pack(self, project_id: UUID) -> RepositoryPack | None:
        """Tell how it stands with the pack, or return ``None`` without one."""
        path = f"/api/projects/{project_id}/repository-pack"
        return read(_PACK, await self._ask("GET", path))

    async def repository_folder(
        self, project_id: UUID, path: str = ""
    ) -> RepositoryFolder | None:
        """Tell what lies in a folder of the pack, or return ``None`` without one.

        Without a ``path`` it is the top of the repository.
        """
        asked = f"/api/projects/{project_id}/repository-pack/folder"
        return read(_FOLDER, await self._ask("GET", asked, path=path))

    def load_pack(self, project_id: UUID, commit: str) -> AsyncIterator[bytes]:
        """Return the pack as a ZIP archive, in pieces, when it holds the ``commit``."""
        path = f"/api/projects/{project_id}/repository-pack/content"
        return self._parts(f"{path}?{urlencode({'commit': commit})}")

    def load_file_of_repository(
        self, project_id: UUID, path: str, commit: str
    ) -> AsyncIterator[bytes]:
        """Return a file of the pack, in pieces. The folder names the ``commit``."""
        query = urlencode({"path": path, "commit": commit})
        return self._parts(f"/api/projects/{project_id}/repository-pack/file?{query}")


def _file(project_id: UUID, name: str) -> str:
    return f"/api/projects/{project_id}/files/{quote(name, safe='')}"

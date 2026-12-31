"""Say why a name is not free for a new file."""

from __future__ import annotations

from typing import Final
from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction

_ON_THE_DISK_ALONE: Final = (
    "A file of this name lies on the disk, and the project does not list it. A person"
    " put it there, or removed it for good. Save yours under another name, or ask a"
    " person to move that one away on the disk."
)


async def why_other_case(data: Transaction, project_id: UUID, name: str) -> str | None:
    """Say why the capital letters of a new name are in the way, or return ``None``."""
    other = await data.files.other_case(project_id, name)
    if other is None:
        return None
    return (
        f"The project has a file {other} already. Names that differ in capital letters"
        " only are the same file on many machines."
    )


async def why_only_on_disk(
    data: Transaction, project_id: UUID, name: str, version: int
) -> str | None:
    """Say why a version of a name that the list does not have cannot be taken in.

    A worker numbers from the disk. A file that was removed stays there, and its name
    is free, so the next version of it is taken.
    """
    if version == 1 or await data.files.was_removed(project_id, name):
        return None
    return _ON_THE_DISK_ALONE

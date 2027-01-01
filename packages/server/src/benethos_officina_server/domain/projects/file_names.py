"""Say why a name is not free for a new file."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction


async def why_other_case(data: Transaction, project_id: UUID, name: str) -> str | None:
    """Say why the capital letters of a new name are in the way, or return ``None``."""
    other = await data.files.other_case(project_id, name)
    if other is None:
        return None
    return (
        f"The project has a file {other} already. Names that differ in capital letters"
        " only are the same file on many machines."
    )

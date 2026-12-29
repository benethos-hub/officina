"""Save the files of a project for an agent in one turn."""

from __future__ import annotations

import asyncio
from typing import Protocol
from uuid import UUID

from agent_xt_agents.files.disk import DiskError, FilesOnDisk
from agent_xt_agents.shared.errors import TurnOverError
from agent_xt_common.messaging.files import FileSaved, ReportFile
from agent_xt_common.messaging.tree import NotAllowed


class Reports(Protocol):
    async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
        """Report a file, or raise ``TurnOverError``."""
        ...


async def save_on_disk(
    files: FilesOnDisk,
    server: Reports,
    agent_id: UUID,
    turn: int,
    name: str,
    content: bytes,
) -> int:
    """Save a file, report it to the server and return its version.

    What the server does not take is removed again. Raise ``DiskError`` then, or
    ``TurnOverError``.
    """
    version = await asyncio.to_thread(files.save, name, content)
    report = ReportFile(
        agent_id=agent_id, turn=turn, name=name, version=version, size=len(content)
    )
    try:
        answer = await server.report_file(report)
    except TurnOverError:
        await asyncio.to_thread(files.remove, name, version)
        raise
    if isinstance(answer, NotAllowed):
        await asyncio.to_thread(files.remove, name, version)
        raise DiskError(answer.reason)
    return version

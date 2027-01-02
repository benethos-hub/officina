"""Say on which side of a project an agent may save a file.

The coordinator puts a file among the attachments when a person asks for it. No other
agent does.
"""

from __future__ import annotations

from typing import Final
from uuid import UUID

from benethos_officina_common.messaging.files import FileSide, SavePart
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.copies import is_in_console
from benethos_officina_server.domain.runs.person import person_in
from benethos_officina_server.shared.files import StoredFile

_OF_THE_COORDINATOR: Final = (
    "This file is an attachment of the project. Only the coordinator changes one, when"
    " a person asks for it. Save yours under another name."
)
_IS_A_RESULT: Final = (
    "A result of the project has this name. Give the attachment another one."
)


def side_of(newest: StoredFile | None, request: SavePart) -> FileSide:
    """Return where a file goes that an agent saves. A name stays on its side."""
    if newest is not None:
        return newest.belongs_to
    return FileSide.ATTACHMENTS if request.as_attachment else FileSide.RESULTS


async def why_not_there(
    data: Transaction, newest: StoredFile | None, request: SavePart
) -> str | None:
    """Say why an agent cannot save a file on its side, or return ``None``."""
    if side_of(newest, request) == FileSide.RESULTS:
        return _IS_A_RESULT if request.as_attachment else None
    return await _why_no_attachment(data, request.agent_id, request.name)


async def _why_no_attachment(
    data: Transaction, agent_id: UUID, name: str
) -> str | None:
    run_id = await data.agents.run_of(agent_id)
    run = None if run_id is None else await data.runs.one(run_id)
    if run is None or not await is_in_console(data, run):
        return _OF_THE_COORDINATOR
    person = await person_in(data, run, agent_id)
    why = person.why_not()
    # The earlier versions stay. So with the owner alone in the run it is enough that
    # the owner took part.
    if why is None and person.others:
        why = person.why_not_this("file", name)
    return why

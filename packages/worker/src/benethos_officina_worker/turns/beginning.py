"""What an agent begins with, at its start and again after a compaction."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.messaging.beginnings import BeginAnew, NewBeginning
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.connection.requests import Requests
from benethos_officina_worker.turns.agent import first_prompt
from benethos_officina_worker.turns.attachments import AttachmentsOfAgent


@dataclass(frozen=True)
class Beginning:
    """What an agent would begin with now, with what stays of its history."""

    prompt: str
    new: NewBeginning


# Asks for it. What the memory and the project have can have changed. What the
# repository says to agents stays the same in a run, so it is handed in.
AskBeginning = Callable[[str | None], Awaitable[Beginning]]


def beginning_for(
    briefing: Briefing,
    server: Requests,
    agent_id: UUID,
    attachments: AttachmentsOfAgent,
) -> AskBeginning | None:
    """Return how an agent begins anew. A run that folds a talk never does."""
    if briefing.console is not None and briefing.console.folds:
        return None
    if briefing.talk is not None and briefing.talk.folds_to_size is not None:
        return None

    async def ask(from_repository: str | None) -> Beginning:
        new = await server.begin_anew(BeginAnew(agent_id=agent_id, turn=briefing.turn))
        now = briefing.model_copy(
            update={
                "today": new.today,
                "from_memory": new.from_memory,
                "console": new.console,
            }
        )
        prompt = first_prompt(now, await attachments.now(), from_repository)
        return Beginning(prompt, new)

    return ask

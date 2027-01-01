"""Say what an agent begins with now, when its history is compacted."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TypeVar

from benethos_officina_common.messaging.beginnings import AnsweredQuestion, NewBeginning
from benethos_officina_common.messaging.turns import PersonMessage
from benethos_officina_common.texts import MAX_NAMES
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.briefing import console_briefing
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.memory.by_subject import given_from_memory
from benethos_officina_server.domain.memory.from_below import undecided
from benethos_officina_server.domain.memory.with_task import first_lines
from benethos_officina_server.domain.memory.wording import write_undecided
from benethos_officina_server.domain.turns.day import day_in_words
from benethos_officina_server.shared.records import Agent, Run

One = TypeVar("One", PersonMessage, AnsweredQuestion)

# The most characters that all messages of persons have together, and all answers. One
# character takes up to 6 bytes in a message, and NATS carries 1 MiB.
_MOST = 50_000
# The same for the points of the agent.
_POINTS = 8_000


async def new_beginning(
    data: Transaction, run: Run, agent: Agent, summaries: SummarySizes
) -> NewBeginning:
    """Return what the memory and the project have for an agent as it is now.

    With it comes what stays word for word of its history. The task and the texts of
    the type are in its briefing and do not change.
    """
    messages = await data.person_messages.held_by(agent.id)
    answers = [
        AnsweredQuestion(call_id=one.call_id, question=one.question, answer=one.result)
        for one in await data.calls.answered(agent.id)
        if one.question is not None and one.result is not None
    ]
    own = await data.points.in_use([agent.id])
    lines = first_lines(own[:MAX_NAMES], _POINTS)
    stay = _newest(messages, [len(one.text) for one in messages])
    said = _newest(answers, [len(one.question) + len(one.answer) for one in answers])
    return NewBeginning(
        today=day_in_words(datetime.now(UTC).astimezone()),
        from_memory=await given_from_memory(data, run, agent),
        console=await console_briefing(data, run, agent, summaries, begins=True),
        messages=stay,
        answers=said,
        left_out=len(messages) - len(stay) + len(answers) - len(said),
        own_points="\n".join(lines) or None,
        numbers=tuple(one.id for one in own[: len(lines)]),
        undecided=write_undecided(await undecided(data, agent)) or None,
    )


def _newest(given: Sequence[One], sizes: Sequence[int]) -> tuple[One, ...]:
    """Return as many of the newest ones as fit, in their order."""
    count = size = 0
    for one in reversed(sizes[-MAX_NAMES:]):
        size += one
        if size > _MOST:
            break
        count += 1
    return tuple(given[len(given) - count :])

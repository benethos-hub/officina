"""Write what a run of a console carries from the runs before it.

Each run leaves a summary. The coordinator writes it. The server refuses one that is
too long and cuts none.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from agent_xt_common.messaging.console import SummarizeRun
from agent_xt_common.states import Author
from agent_xt_common.texts import MAX_LONG_TEXT
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.console.outcome import NotDoneError, Outcome
from agent_xt_server.shared.records import Run, RunOfConsole


@dataclass(frozen=True)
class SummarySizes:
    """The most characters of what a coordinator writes for its later runs."""

    run: int = 1_000


async def conversation_before(data: Transaction, run: Run) -> str | None:
    """Return what a run of a console gets of the ones before it, if there are any."""
    if run.thread_id is None or run.place is None:
        return None
    earlier = await data.conversations.before(run.thread_id, run.place)
    return write_conversation(earlier) if earlier else None


def write_conversation(earlier: Sequence[RunOfConsole]) -> str:
    """Write the summaries of the runs and then the newest answer whole.

    No text is cut. When all of it is longer than a briefing can carry, the oldest
    runs are named and not told. The coordinator can read them.
    """
    told = {one.place: _told(one) for one in earlier}
    answered = [one for one in earlier if one.answer is not None]
    last = ""
    # The answer of a run without a summary is there already.
    if answered and answered[-1].summary is not None:
        newest = answered[-1]
        last = f"Your newest answer, whole, from run {newest.place}:\n{newest.answer}"
    for one in earlier:
        text = "\n\n".join([*told.values(), last]).strip()
        if len(text) <= MAX_LONG_TEXT:
            break
        told[one.place] = f"{_name(one)} It is too long to be told here. Use read_run."
    return text


def _name(run: RunOfConsole) -> str:
    return f"Run {run.place}, {run.state}."


def _told(run: RunOfConsole) -> str:
    """Write the summary of a run, or all that there is in place of one."""
    if run.summary is not None:
        return f"{_name(run)} Its summary:\n{run.summary}"
    parts = [f"{_name(run)} It left no summary."]
    if run.entered_by != Author.SERVER:
        parts.append(f"A person wrote:\n{run.task}")
    if run.answer is not None:
        parts.append(f"You answered:\n{run.answer}")
    if run.failure is not None:
        parts.append(f"It failed with {run.failure.error}:\n{run.failure.message}")
    return "\n".join(parts)


async def summarize(
    data: Transaction, run: Run, request: SummarizeRun, sizes: SummarySizes
) -> Outcome:
    """Store the summary of a run, or raise ``NotDoneError``."""
    refuse_longer(request.text, sizes.run)
    await data.conversations.summarize(run.id, request.text)
    return Outcome("The summary is stored.")


def refuse_longer(summary: str, size: int) -> None:
    if len(summary) > size:
        raise NotDoneError(
            f"The summary has {len(summary)} characters, and {size} is the limit."
            " Nothing was stored. Say it in fewer words. Keep each question and offer"
            " to the person in its own words."
        )

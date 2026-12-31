"""Write what a run of a console carries from the runs before it.

Each run leaves a summary. Older ones are folded into the summary of the conversation.
The coordinator writes both. The server refuses one that is much too long and cuts none.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from benethos_officina_common.messaging.console import (
    SummarizeConversation,
    SummarizeRun,
)
from benethos_officina_common.states import Author
from benethos_officina_common.texts import MAX_LONG_TEXT
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.runs.given_files import tasks_with_files
from benethos_officina_server.shared.records import Run, RunOfConsole


@dataclass(frozen=True)
class SummarySizes:
    """The most characters of what a coordinator writes for its later runs."""

    run: int = 1_000
    # Past this many characters of the runs together, the oldest are folded.
    runs: int = 6_000
    conversation: int = 4_000
    # The same two for the texts of a chat and for the summary of its older ones.
    texts_of_chat: int = 60_000
    chat: int = 4_000


async def conversation_before(data: Transaction, run: Run) -> str | None:
    """Return what a run of a console gets of the ones before it, if there are any.

    A run that folds gets the summary of the conversation and the summaries that leave.
    """
    if run.thread_id is None or run.place is None:
        return None
    fold = await data.conversations.newest_fold(run.thread_id, run.place)
    after = fold.folds_to if fold else 0
    before = run.place if run.folds_to is None else run.folds_to + 1
    earlier = await data.conversations.between(run.thread_id, after, before)
    earlier = await tasks_with_files(data, run.thread_id, earlier)
    newest = None
    if run.folds_to is None:
        newest = await data.conversations.newest_answered(run.thread_id, run.place)
    so_far = fold.conversation if fold else None
    return write_conversation(earlier, newest, so_far) or None


def write_conversation(
    earlier: Sequence[RunOfConsole],
    newest: RunOfConsole | None = None,
    so_far: str | None = None,
) -> str:
    """Write the summary of the conversation, those of the runs and the newest answer.

    No text is cut. When all of it is longer than a briefing can carry, the oldest
    runs are named and not told. The coordinator can read them.
    """
    first = f"The conversation so far, in your words:\n{so_far}" if so_far else ""
    told = {one.place: _told(one) for one in earlier}
    last = ""
    # The answer of a run without a summary is there already.
    if newest is not None and (newest.summary is not None or newest.place not in told):
        last = f"Your newest answer, whole, from run {newest.place}:\n{newest.answer}"

    def written() -> str:
        return "\n\n".join(one for one in (first, *told.values(), last) if one)

    for one in earlier:
        if len(written()) <= MAX_LONG_TEXT:
            break
        told[one.place] = f"{_name(one)} It is too long to be told here. Use read_run."
    return written()


def size_of(run: RunOfConsole) -> int:
    """Return how much a later run carries of a run."""
    return len(_told(run) if run.summary is None else run.summary)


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
    data: Transaction,
    run: Run,
    request: SummarizeRun | SummarizeConversation,
    sizes: SummarySizes,
) -> Outcome:
    """Store the summary that a run leaves, or raise ``NotDoneError``."""
    match request:
        case SummarizeRun(text=text) if run.folds_to is None:
            _refuse_longer(text, sizes.run)
            await data.conversations.summarize(run.id, text)
        case SummarizeConversation(text=text) if run.folds_to is not None:
            _refuse_longer(text, sizes.conversation)
            await data.conversations.fold(run.id, text)
        case _:
            raise NotDoneError("This run does not leave such a summary.")
    return Outcome("The summary is stored.")


def _refuse_longer(summary: str, size: int) -> None:
    # A model cannot count characters, and to write it once more costs a whole request.
    # So a summary may pass by a quarter the size that the coordinator is told.
    if len(summary) > size * 5 // 4:
        raise NotDoneError(
            f"The summary has {len(summary)} characters, and {size} is the limit."
            " Nothing was stored. Say it in fewer words. Keep each question and offer"
            " to the person in its own words."
        )

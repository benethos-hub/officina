"""Put together what was said in a chat before a run."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from benethos_officina_common.messaging.chats import MAX_SAID, MAX_TALK, Said, Talk
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.chats.used import used_in_words
from benethos_officina_server.domain.runs.given_files import tasks_with_files
from benethos_officina_server.shared.records import Run, RunOfConsole


async def talk_before(
    data: Transaction, run: Run, summary_size: int = 4_000
) -> Talk | None:
    """Return the talk before a run of a chat, or ``None`` for any other run.

    A run that folds gets what its summary will stand for, and nothing after it.
    ``summary_size`` is how long that summary can be.
    """
    if run.thread_id is None or run.place is None:
        return None
    if await data.chats.one(run.thread_id) is None:
        return None
    fold = await data.conversations.newest_fold(run.thread_id, run.place)
    after = fold.folds_to if fold else 0
    before = run.place if run.folds_to is None else run.folds_to + 1
    earlier = await data.conversations.between(run.thread_id, after, before)
    used = await data.conversations.used_tools(run.thread_id, after, before)
    names = [one.name for one in await data.given_files.of_thread(run.thread_id)]
    talk = in_a_talk(
        [
            replace(one, used=used_in_words(used.get(one.place, ()), names))
            for one in await tasks_with_files(data, run.thread_id, earlier)
        ]
    )
    return talk.model_copy(
        update={
            "summary": fold.conversation if fold else None,
            "folds_to_size": None if run.folds_to is None else summary_size,
        }
    )


def in_a_talk(runs: Sequence[RunOfConsole]) -> Talk:
    """Return the texts of the runs, as many of the newest as one briefing carries.

    A text that got no answer stays, since the next one can build on it.
    """
    said: list[Said] = []
    size = 0
    for run in reversed(runs):
        texts = [Said(by="person", text=run.task)]
        if run.answer:
            texts.append(Said(by="agent", text=run.answer, used=run.used))
        size += size_of(run)
        if size > MAX_TALK or len(said) + len(texts) > MAX_SAID:
            return Talk(said=tuple(said), begins_later=True)
        said = texts + said
    return Talk(said=tuple(said))


def size_of(run: RunOfConsole) -> int:
    """Return how many characters a run adds to a talk."""
    return len(run.task) + len(run.answer or "") + len(run.used or "")

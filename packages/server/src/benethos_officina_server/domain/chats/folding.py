"""Enter a run of a chat that folds its oldest texts into a summary.

Until that run has ended, the runs of the chat get every text. The page shows a person
all of them at any time.
"""

from __future__ import annotations

from typing import Final
from uuid import UUID, uuid4

from benethos_officina_common.states import Author, RunState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.talk import size_of
from benethos_officina_server.domain.runs.first_agents import (
    add_run,
    chat_partner,
    first_agent,
)
from benethos_officina_server.domain.runs.line import ENDS
from benethos_officina_server.domain.texts import how_many_leave
from benethos_officina_server.shared.records import NewRun, Run

_TASK: Final = (
    "[A note of the system: the person did not write this.] The chat has become long."
    " Fold all that stands above into one summary, and end this run with end_fold. The"
    " summary takes the place of these texts in your later answers. The person still"
    " reads every text.\n\n"
    "Keep what the person asked and what came out, what they told of themselves and of"
    " their matter, what they decided and how they want to be answered. Keep numbers,"
    " names, the names of files and the addresses of pages as they stand. Repeat a"
    " question that nobody answered in its own words. A summary that stands above goes"
    " into the new one."
    " Write in the language of the person."
)


async def fold_long_chat(
    data: Transaction, catalog: Catalog, run: Run, most: int
) -> tuple[UUID, ...]:
    """Enter a run that folds, when the texts of a chat are longer than ``most``.

    ``run`` has just finished. When another text waits, the run after that one looks
    again. A run that folds is never followed by another one.
    """
    if run.thread_id is None or run.place is None or run.folds_to is not None:
        return ()
    if await data.chats.one(run.thread_id) is None:
        return ()
    line = await data.runs.of_thread(run.thread_id)
    if any(one.state not in ENDS for one in line):
        return ()
    fold = await data.conversations.newest_fold(run.thread_id, run.place)
    after = fold.folds_to if fold else 0
    carried = await data.conversations.between(run.thread_id, after, run.place + 1)
    leaving = how_many_leave([size_of(one) for one in carried], most)
    if not leaving:
        return ()
    kind = chat_partner(catalog).model_copy(update={"tools": (), "skills": ()})
    new = NewRun(
        id=uuid4(),
        task=_TASK,
        state=RunState.OPENED,
        entered_by=Author.SERVER,
        thread_id=run.thread_id,
        place=len(line) + 1,
        folds_to=carried[leaving - 1].place,
    )
    await add_run(data, new, first_agent(catalog, new.id, _TASK, kind))
    return (new.id,)

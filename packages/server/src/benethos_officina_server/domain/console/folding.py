"""Enter a run of a console that folds the summaries of the oldest runs.

They become one text, the summary of the conversation. Until that run has ended, the
runs of the console get every summary.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from uuid import UUID, uuid4

from benethos_officina_common.descriptions.agent_types import FOLDING_TOOLS, Tool
from benethos_officina_common.states import Author, RunState, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.conversation import SummarySizes, size_of
from benethos_officina_server.domain.runs.first_agents import (
    UnknownTypeError,
    add_run,
    coordinator_of,
    first_agent,
)
from benethos_officina_server.shared.records import NewRun, Run, RunOfConsole

_BEGIN = (
    "The summaries of your earlier runs have become long. Fold those that you get here"
    " into one summary of the conversation."
)
_NOTES = (
    "First write a note of what later runs must know for longer: the goals that are"
    " open, what the person decided and what you agreed on. Change a note that you have"
    " when it speaks of the same."
)
_NOTES_AND_POINTS = (
    "First keep what must be known for longer.\n\n"
    "- What the agents of every later thread have to know belongs in the memory of the"
    " project, such as what the person decided for all work. Look there first, with"
    " search_memory and with list_points for what is offered already. Mark what is"
    " missing with mark_point. It is only offered. You decide on it in a later run, or"
    " a person does.\n"
    "- What you plan, the goals that are open and what you agreed on with the person"
    " belongs in your notes. Change a note that you have when it speaks of the same."
)
_END = (
    "Then end this run with end_fold and the new summary. It takes the place of the"
    " conversation so far and of every summary that you get here. Nothing else of them"
    " stays with you. Say what was asked and decided and what is still open. Repeat a"
    " question or an offer that nobody answered in its own words, with the number of"
    " its run."
)
_FOR_POINTS: frozenset[Tool] = frozenset({"mark_point", "search_memory", "list_points"})

_log = logging.getLogger(__name__)


async def fold_when_long(
    data: Transaction, catalog: Catalog, run: Run, sizes: SummarySizes
) -> tuple[UUID, ...]:
    """Enter a run that folds, when a run that finished left too much. Return it.

    It is entered when nothing waits in the line of the console, so it begins at once.
    A run that folds is never followed by another one. The runs are locked.
    """
    if run.thread_id is None or run.place is None or run.folds_to is not None:
        return ()
    console = await data.threads.one(run.thread_id)
    if console is None or console.kind != ThreadKind.CONSOLE or console.held:
        return ()
    unfinished = await data.runs.unfinished(console.project_id)
    if any(one.thread_id == console.id for one in unfinished):
        return ()
    fold = await data.conversations.newest_fold(console.id, run.place)
    after = fold.folds_to if fold else 0
    carried = await data.conversations.between(console.id, after, run.place + 1)
    leaving = those_that_leave(carried, sizes.runs)
    project = await data.projects.one(console.project_id)
    if not leaving or project is None:
        return ()
    try:
        kind = coordinator_of(catalog, project)
    except UnknownTypeError as error:
        # The end of the run counts more.
        _log.error("A console is not folded, since there is no type %s.", error)
        return ()
    tools = tuple(tool for tool in kind.tools if tool in FOLDING_TOOLS)
    kind = kind.model_copy(update={"tools": tools})
    task = _task(tools)
    new = NewRun(
        id=uuid4(),
        task=task,
        state=RunState.OPENED,
        entered_by=Author.SERVER,
        thread_id=console.id,
        place=len(await data.runs.of_thread(console.id)) + 1,
        folds_to=leaving[-1].place,
    )
    await add_run(data, new, first_agent(catalog, new.id, task, kind))
    return (new.id,)


def _task(tools: Collection[Tool]) -> str:
    """Say what the coordinator does. Its type can leave out the tools for points."""
    if "write_note" not in tools:
        return f"{_BEGIN}\n\n{_END}"
    keeps = _NOTES_AND_POINTS if set(tools) >= _FOR_POINTS else _NOTES
    return "\n\n".join([_BEGIN, keeps, _END])


def those_that_leave(carried: Sequence[RunOfConsole], size: int) -> list[RunOfConsole]:
    """Return the oldest runs when all of them together are longer than a size.

    The newest ones stay that fill half of it, and the last one in any case. So a fold
    does not follow each run.
    """
    if sum(size_of(one) for one in carried) <= size:
        return []
    stays, left = 0, size // 2
    for one in reversed(carried):
        left -= size_of(one)
        if stays and left < 0:
            break
        stays += 1
    return list(carried[: len(carried) - stays])

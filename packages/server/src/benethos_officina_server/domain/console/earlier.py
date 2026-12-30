"""Tell the coordinator an earlier run of its console, whole."""

from __future__ import annotations

from collections.abc import Sequence

from benethos_officina_common.messaging.console import ReadRun
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    Event,
    MessageNotTaken,
    MessageTaken,
    ToolCalled,
    ToolReturned,
)
from benethos_officina_common.states import Author
from benethos_officina_common.texts import Text
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.briefing import write_notice
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.texts import CUT
from benethos_officina_server.shared.records import Notice, Run

# The characters of one part. With the words around it, it fits into one answer.
PART = 15_000
# The events that are read at once.
_PAGE = 1_000
# What these calls hold stands at the end of a run.
_ENDS_A_RUN = {"end_run", "end_fold"}


async def read_run(data: Transaction, reader: Run, request: ReadRun) -> Outcome:
    """Return a part of an earlier run, or raise ``NotDoneError``."""
    if reader.thread_id is None or reader.place is None:
        raise NotDoneError("This run belongs to no console.")
    if request.run >= reader.place:
        raise NotDoneError(
            f"Only a run before this one can be read. This is run {reader.place}."
        )
    line = await data.runs.of_thread(reader.thread_id)
    run = next(one for one in line if one.place == request.run)
    text = write_run(run, await data.notices.of_run(run.id), await _events(data, run))
    parts = [text[start : start + PART] for start in range(0, len(text), PART)]
    if request.part > len(parts):
        raise NotDoneError(f"Run {request.run} has {len(parts)} parts.")
    part = parts[request.part - 1]
    if len(parts) == 1:
        return Outcome(part)
    return Outcome(f"This is part {request.part} of {len(parts)}.\n\n{part}")


async def _events(data: Transaction, run: Run) -> list[Event]:
    found = await data.events.of_run(run.id, 0, _PAGE)
    page = found
    while len(page) == _PAGE:
        page = await data.events.of_run(run.id, page[-1].position, _PAGE)
        found += page
    return [one.event for one in found]


def write_run(run: Run, notices: Sequence[Notice], events: Sequence[Event]) -> str:
    """Write what a run was asked, what happened in it and what it left."""
    parts = [f"Run {run.place}, {run.state}."]
    if run.entered_by != Author.SERVER and run.folds_to is None:
        parts.append(f"A person wrote:\n{run.task}")
    if run.folds_to is not None:
        parts.append(_fold(run))
    parts += [write_notice(one) for one in notices]
    parts += [text for one in events if (text := _in_words(one)) is not None]
    if run.summary is not None:
        parts.append(f"Your summary of it:\n{run.summary}")
    return "\n\n".join(parts)


def _fold(run: Run) -> str:
    told = f"You folded the summaries of the runs up to {run.folds_to}."
    if run.entered_by == Author.SERVER:
        return told
    told = f"A person asked you to sum up the conversation. {told}"
    return told if run.keep is None else f"{told}\nIt had to keep:\n{run.keep}"


def _in_words(event: Event) -> str | None:
    match event:
        case MessageTaken(data=message):
            return f"The person wrote while you worked:\n{_whole(message.text)}"
        case MessageNotTaken(data=message):
            return f"The person wrote, and you did not get it:\n{_whole(message.text)}"
        case ToolCalled(data=call) if call.tool not in _ENDS_A_RUN:
            return f"You called {call.tool} with:\n{_whole(call.arguments)}"
        case ToolReturned(data=back) if back.tool not in _ENDS_A_RUN:
            return f"{back.tool} returned:\n{_whole(back.result)}"
        case AgentFinished(data=end):
            return f"You answered:\n{_whole(end.result)}"
        case AgentFailed(data=end):
            return f"The run failed with {end.error}:\n{_whole(end.message)}"
        case _:
            return None


def _whole(text: Text) -> str:
    """Return a text of an event. The worker cuts only what no event can hold."""
    return text.text + (CUT if text.cut else "")

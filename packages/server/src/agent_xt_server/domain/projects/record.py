"""Write down what the earlier runs of a thread were asked and answered.

The first agent of a run gets this record. No model writes or shortens it.
"""

from __future__ import annotations

from agent_xt_common.messaging.turns import MAX_RECORD
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.texts import shortened
from agent_xt_server.shared.records import EarlierRun, Run

_MAX_TASK = 1_000
_MAX_ANSWER = 1_500
_MAX_BRANCHES = 10


async def record_for(data: Transaction, run: Run) -> str | None:
    """Return the record of the runs before one, or ``None`` when there is none.

    A run that never began left nothing and is not part of it.
    """
    if run.thread_id is None or run.place is None:
        return None
    thread = await data.threads.one(run.thread_id)
    earlier = await data.runs.earlier(run.thread_id, run.place)
    if thread is None or not earlier:
        return None
    return write_record(thread.title, earlier)


def write_record(title: str, earlier: list[EarlierRun]) -> str:
    """Write the record. The oldest runs are left out when it is too long.

    ``earlier`` holds at least one run, in their order. The newest one fits.
    """
    parts = [_part(one) for one in earlier]
    left_out = 0
    while len(record := _joined(title, left_out, parts)) > MAX_RECORD:
        del parts[0]
        left_out += 1
    return record


def _joined(title: str, left_out: int, parts: list[str]) -> str:
    about = f"The thread has the title: {title}"
    if left_out:
        runs = "run is" if left_out == 1 else f"{left_out} runs are"
        about += f"\nThe record was too long. The oldest {runs} left out."
    return "\n\n".join([about, *parts])


def _part(run: EarlierRun) -> str:
    text = f"Run {run.place}, {run.state}.\nIts task: {shortened(run.task, _MAX_TASK)}"
    if run.answer is not None:
        text += f"\nIts answer: {shortened(run.answer, _MAX_ANSWER)}"
    if run.unfinished:
        named = ", ".join(run.unfinished[:_MAX_BRANCHES])
        more = len(run.unfinished) - _MAX_BRANCHES
        text += f"\nWork of agents that did not finish lies in: {named}"
        text += f" and {more} more" if more > 0 else ""
    return text

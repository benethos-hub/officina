"""Bring the confirmed results of a project into the branch that threads start from.

In a project that names its Git server a request to merge is made instead. The module
``requesting`` does that.

A project brings one result in at a time. A worker moves the branch. When it cannot go
forward, agents bring both together first, and the other results wait until then.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from benethos_officina_common.messaging.turns import BroughtIn
from benethos_officina_common.states import ResultReason, ResultState, RunPurpose
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.bringing_in import (
    moves_start,
    next_of,
    server_for_requests,
    work_of,
)
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.joining import (
    crew_of,
    enter_check,
    enter_joining,
    why_not,
)
from benethos_officina_server.domain.runs.line import ENDS, Effect
from benethos_officina_server.domain.runs.live import Change
from benethos_officina_server.domain.runs.notices import tell_of_result
from benethos_officina_server.domain.runs.requesting import (
    WHY_NO_REQUEST,
    after_request,
    hand_out_requests,
)
from benethos_officina_server.shared.records import Run, Thread
from benethos_officina_server.shared.results import StoredResult

# So often agents bring a result together with the start until it stays out.
MAX_ROUNDS = 2

# Why a result stayed out, for the coordinator.
_WHY_OUT = {
    ResultReason.NO_AGENT: "The start of new threads holds other work, and there is no"
    " type of agent that brings both together.",
    ResultReason.NOT_FINISHED: "The start of new threads holds other work. The agent"
    " that was to bring both together or to check it did not finish.",
    ResultReason.GAVE_UP: "The start of new threads holds other work. An agent could"
    " not bring both together.",
    ResultReason.TESTS_FAILED: "The start of new threads holds other work. The tests"
    " failed after an agent had brought both together.",
    ResultReason.WORK_MISSING: "The start of new threads holds other work. What an"
    " agent made of both does not hold the work of this thread.",
    ResultReason.REFUSED: "The start of new threads holds other work. A second agent"
    " found something wrong in how both were brought together.",
    ResultReason.UNSURE: "The start of new threads holds other work. A second agent"
    " could not say whether both were brought together well.",
    ResultReason.MOVED_AGAIN: "The start of new threads moved again each time an agent"
    " had brought both together.",
}


def why_in_words(result: StoredResult) -> str | None:
    """Say why a result stayed out or has no request to merge, if it is so."""
    if result.reason is None:
        return None
    not_requested = result.state == ResultState.NOT_REQUESTED
    return (WHY_NO_REQUEST if not_requested else _WHY_OUT)[result.reason]


async def hand_out(data: Transaction, catalog: Catalog, project_id: UUID) -> Effect:
    """Do what is next for the results that wait. The project is locked.

    A thread whose copies are not closed yet can still bring its work, so it is passed
    over until then.
    """
    effect = await _settle_with_remote(data, catalog, project_id)
    return effect.with_other(await _hand_out_next(data, catalog, project_id))


async def _settle_with_remote(
    data: Transaction, catalog: Catalog, project_id: UUID
) -> Effect:
    """Let agents make a request for each result, when the project has them made.

    A project can change while a result waits. When it neither moves its start nor names
    a product any more, nothing follows from that result. A result that a worker is
    bringing in is passed over, since the report of the worker says what became of it.
    """
    project = await data.projects.one(project_id)
    if project is None or moves_start(project):
        return Effect()
    closing = await _closing(data, project_id)
    bringing = await data.tasks.unended(project_id, "bring_in")
    busy = closing | {one.run_id for one in bringing}
    waiting = []
    for thread in await on_their_way(data, project_id):
        line = await data.runs.of_thread(thread.id)
        if _is(thread, ResultState.WAITING) and all(run.id not in busy for run in line):
            waiting.append(thread)
    if (git_server := server_for_requests(project)) is not None:
        return await hand_out_requests(data, catalog, project, git_server, waiting)
    effect = Effect()
    for thread in waiting:
        await data.threads.end_result(thread.id, ResultState.NOT_ASKED)
        effect = effect.with_other(_changed(thread))
    return effect


async def _closing(data: Transaction, project_id: UUID) -> set[UUID]:
    """Return the runs of a project whose copies are not closed yet."""
    return {one.run_id for one in await data.tasks.unended(project_id, "close_copy")}


async def _hand_out_next(
    data: Transaction, catalog: Catalog, project_id: UUID
) -> Effect:
    """Store a task to bring the next result in, unless another one is out."""
    effect = Effect()
    if await data.tasks.unended(project_id, "bring_in"):
        return effect
    closing = await _closing(data, project_id)
    for thread in await on_their_way(data, project_id):
        if _is(thread, ResultState.REQUESTING):
            continue
        line = await data.runs.of_thread(thread.id)
        joins = _is(thread, ResultState.JOINING)
        if joins and any(one.purpose and one.state not in ENDS for one in line):
            return effect
        if any(run.id in closing for run in line):
            if joins:
                return effect
            continue
        found = await next_of(data, line)
        if found is None:
            await data.threads.end_result(thread.id, ResultState.NOTHING)
            effect = effect.with_other(_changed(thread))
        elif joins and found.run.purpose is None:
            # The agent said that it was done and left no commit.
            missing = ResultReason.WORK_MISSING
            effect = effect.with_other(
                await _stay_out(data, catalog, thread, line, missing)
            )
        else:
            await data.threads.set_result_commit(thread.id, found.commit)
            root, *_ = await data.agents.of_run(found.run.id)
            await data.tasks.add(uuid4(), root.id, "bring_in")
            return effect.with_other(Effect(task_added=True))
    return effect


async def on_their_way(data: Transaction, project_id: UUID) -> list[Thread]:
    """Return the threads whose result is on its way, the next one first."""
    asked = [
        (one.result.state != ResultState.JOINING, one.result.asked_at, one)
        for one in await data.threads.of_project(project_id)
        if one.result is not None and one.result.state in _ON_THEIR_WAY
    ]
    return [thread for *_, thread in sorted(asked, key=lambda one: one[:2])]


_ON_THEIR_WAY = (ResultState.WAITING, ResultState.JOINING, ResultState.REQUESTING)


def _is(thread: Thread, state: ResultState) -> bool:
    return thread.result is not None and thread.result.state == state


def _changed(thread: Thread) -> Effect:
    change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
    return Effect(changes=(change,))


async def take_in(
    data: Transaction, catalog: Catalog, thread: Thread, run: Run, answer: BroughtIn
) -> Effect:
    """Store what a worker did with a result, and do what follows. All is locked.

    ``run`` left the commit that the worker was to bring in.
    """
    line = await data.runs.of_thread(thread.id)
    match answer.state:
        case "beside":
            effect = await _join(data, catalog, thread, line, run, answer.branch)
        case "to_check":
            effect = await _check(data, catalog, thread, line, run, answer)
        case "lost":
            missing = ResultReason.WORK_MISSING
            effect = await _stay_out(data, catalog, thread, line, missing)
        case state:
            await data.threads.end_result(thread.id, ResultState(state), answer.branch)
            effect = Effect()
    rest = await hand_out(data, catalog, thread.project_id)
    return effect.with_other(_changed(thread)).with_other(rest)


async def _join(
    data: Transaction,
    catalog: Catalog,
    thread: Thread,
    line: list[Run],
    run: Run,
    branch: str | None,
) -> Effect:
    """Let an agent bring a result together with the start, unless that is no use."""
    project = await data.projects.one(thread.project_id)
    crew = None if project is None else crew_of(catalog, project)
    await data.threads.end_result(thread.id, ResultState.JOINING, branch)
    if crew is None:
        # Nobody tried, so the thread stays as it was closed.
        state, why = ResultState.BESIDE, ResultReason.NO_AGENT
        await data.threads.end_result(thread.id, state, branch, why)
        return Effect()
    rounds = [
        one
        for one in line
        if one.purpose == RunPurpose.JOINING
        and thread.result is not None
        and one.opened_at > thread.result.asked_at
    ]
    if len(rounds) >= MAX_ROUNDS:
        again = ResultReason.MOVED_AGAIN
        return await _stay_out(data, catalog, thread, line, again)
    return await enter_joining(data, crew, thread, line, str(run.commit))


async def _check(
    data: Transaction,
    catalog: Catalog,
    thread: Thread,
    line: list[Run],
    run: Run,
    answer: BroughtIn,
) -> Effect:
    project = await data.projects.one(thread.project_id)
    crew = None if project is None else crew_of(catalog, project)
    await data.threads.end_result(thread.id, ResultState.JOINING, answer.branch)
    if crew is None or answer.start is None or run.commit is None:
        # The types went away between two runs.
        gone = ResultReason.NO_AGENT
        return await _stay_out(data, catalog, thread, line, gone)
    found = await next_of(data, line)
    return await enter_check(
        data,
        crew,
        thread,
        line,
        run.commit,
        answer.start,
        answer.files,
        more=answer.more,
        in_doubt=found is not None and found.in_doubt,
    )


async def after_run_for_result(data: Transaction, catalog: Catalog, run: Run) -> Effect:
    """Do what follows from the end of a run that the server entered for a result."""
    if run.thread_id is None:
        return Effect()
    thread = await data.threads.one(run.thread_id)
    if thread is None:
        return Effect()
    if run.purpose == RunPurpose.REQUEST_TO_MERGE:
        return await after_request(data, catalog, thread, run)
    if not _is(thread, ResultState.JOINING):
        return Effect()
    effect = _changed(thread)
    if found := await why_not(data, run):
        line = await data.runs.of_thread(thread.id)
        reason, said = found
        effect = effect.with_other(
            await _stay_out(data, catalog, thread, line, reason, said)
        )
    return effect.with_other(await hand_out(data, catalog, thread.project_id))


async def _stay_out(
    data: Transaction,
    catalog: Catalog,
    thread: Thread,
    line: list[Run],
    reason: ResultReason,
    said: str = "",
) -> Effect:
    """Leave the start where it is, open the thread again and tell the coordinator."""
    now = await data.threads.one(thread.id)
    branch = None if now is None or now.result is None else now.result.start_branch
    if (work := work_of(line)) is not None and work.commit is not None:
        await data.threads.set_result_commit(thread.id, work.commit)
    state = ResultState.BESIDE
    await data.threads.end_result(thread.id, state, branch, reason, said or None)
    await data.threads.reopen(thread.id)
    why = f"{_WHY_OUT[reason]}\n{said}".strip()
    begun = await tell_of_result(data, catalog, thread, line[-1], why)
    return Effect(others=begun).with_other(_changed(thread))

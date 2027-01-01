"""Say what follows from a confirmed result, and what of it a worker brings in."""

from __future__ import annotations

from dataclasses import dataclass

from benethos_officina_common.messaging.events import AgentFinished
from benethos_officina_common.messaging.outcomes import Checked, Joined, Outcome
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.messaging.turns import BringIn, Source
from benethos_officina_common.states import ResultReason, RunPurpose, RunState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.records import Project, Run, StoredTask


@dataclass(frozen=True)
class Next:
    """What a worker is to bring in next for a thread."""

    # The run that left the commit.
    run: Run
    commit: str
    # What the thread itself left, when an agent brought it together with the start and
    # nobody has looked at that yet.
    joins: str | None = None
    # Whether that has to happen in any case, since the tests could not run.
    in_doubt: bool = False


def moves_start(project: Project) -> bool:
    """Say whether a confirmed result moves the branch that threads start from.

    With a remote they start at the branch there, which no worker moves.
    """
    return (
        project.repository is not None
        and project.remote is None
        and project.moves_start
    )


def server_for_requests(project: Project) -> GitServer | None:
    """Return the product at which a confirmed result becomes a request to merge."""
    if project.repository is None or project.remote is None:
        return None
    return project.git_server


def goes_somewhere(project: Project) -> bool:
    """Say whether something follows from a confirmed result in a project."""
    return moves_start(project) or server_for_requests(project) is not None


def work_of(line: list[Run]) -> Run | None:
    """Return the last run of a thread that finished and left work of the thread."""
    left = [
        one
        for one in line
        if one.state == RunState.FINISHED
        and one.commit is not None
        and one.purpose is None
    ]
    return left[-1] if left else None


async def next_of(data: Transaction, line: list[Run]) -> Next | None:
    """Return what is to be brought in, or ``None`` when the thread left nothing.

    That is what the last agent made of the work and the start, unless it did not get
    there or a second agent refused it. Then it is the work itself.
    """
    work = work_of(line)
    if work is None or work.commit is None:
        return None
    alone = Next(work, work.commit)
    checked: tuple[str | None, Checked] | None = None
    for run in reversed(line[line.index(work) + 1 :]):
        outcome = await outcome_of(data, run)
        if run.purpose == RunPurpose.CHECK and isinstance(outcome, Checked):
            checked = checked or (run.start_commit, outcome)
        if run.purpose != RunPurpose.JOINING:
            continue
        if run.commit is None or why_not_joined(outcome) is not None:
            return alone
        if checked is None or checked[0] != run.commit:
            doubt = isinstance(outcome, Joined) and outcome.tests == "not_run"
            return Next(run, run.commit, joins=work.commit, in_doubt=doubt)
        return Next(run, run.commit) if checked[1].verdict == "yes" else alone
    return alone


async def outcome_of(data: Transaction, run: Run) -> Outcome | None:
    """Return what the first agent of a run left for the server at its end."""
    end = await data.events.end_of(run.id)
    return end.data.outcome if isinstance(end, AgentFinished) else None


def why_not_joined(outcome: Outcome | None) -> ResultReason | None:
    """Say why the end of a run did not bring both together, or ``None`` when it did."""
    match outcome:
        case Joined(start_is_in=False):
            return ResultReason.GAVE_UP
        case Joined(tests="failed"):
            return ResultReason.TESTS_FAILED
        case Joined():
            return None
        case _:
            return ResultReason.NOT_FINISHED


async def bring_in_for(
    data: Transaction, stored: StoredTask, source: Source | None
) -> BringIn | None:
    """Return the task, or ``None`` when there is nothing to bring in any more."""
    run = await data.runs.one(stored.run_id)
    project = await data.projects.of_run(stored.run_id)
    if source is None or run is None or project is None:
        return None
    found = await next_of(data, await data.runs.of_thread(run.thread_id))
    if found is None or found.run.id != run.id:
        return None
    return BringIn(
        id=stored.id,
        run_id=run.id,
        source=source,
        start_branch=project.start_branch,
        commit=found.commit,
        joins=found.joins,
        in_doubt=found.in_doubt,
        # A person does not work in the folder of a repository that the system made.
        with_files=project.makes_repository,
    )

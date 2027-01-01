"""Let agents bring a confirmed result together with the start of its project.

The start is the branch that the threads of a project start from. It moved after the
thread began, so it cannot go forward to the result. One agent brings both together.
When it did more than Git does by itself, a second one checks that. Both are runs of the
thread that the server enters. Nobody confirms them.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final
from uuid import uuid4

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.outcomes import Checked
from benethos_officina_common.states import Author, ResultReason, RunPurpose, RunState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.bringing_in import (
    outcome_of,
    why_not_joined,
    work_of,
)
from benethos_officina_server.domain.catalog import JOINING_WORKFLOW, Catalog
from benethos_officina_server.domain.copies import fitted
from benethos_officina_server.domain.runs.first_agents import add_run, first_agent
from benethos_officina_server.domain.runs.line import Effect, begin_waiting
from benethos_officina_server.domain.runs.notices import last_words
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.runs import NewRun, Run

# How much of the words of an agent stands beside a result.
MAX_SAID = 1_000
# The names of the files in the task of a check stop here, so that the task fits into a
# briefing.
_MAX_NAMED: Final = 8_000
_MORE_FILES: Final = "  - and more files. Compare with Git."

_JOIN = """\
The start of the project moved after the work of this thread had begun. Bring both \
together.

- The work of the thread is the commit {work}. What you have checked out \
holds it.
- The start has the name officina/start.

The work is confirmed. When you have finished, the start moves to your commit."""
_CHECK = """\
An agent brought the work of this thread together with the start of the project. Check \
it before the start moves there.

- The commit to check is {joined}. You have it checked out.
- The work of the thread is the commit {work}.
- The start was the commit {start}.
{what}"""
_ON_ITS_OWN = """\
- In these files the agent did something else than Git does by itself. They had a \
conflict, or the agent changed them on its own:
{files}"""
_NOT_RUN = """\
- The agent says that the tests could not run. Its answer in the record says why. So \
look at every file that both sides changed, and at what each side uses of the other."""


@dataclass(frozen=True)
class Crew:
    """Who brings a result in and who checks it."""

    catalog: Catalog
    workflow: Workflow
    joins: AgentType
    checks: AgentType


def crew_of(catalog: Catalog, project: Project) -> Crew | None:
    """Return the two types, or ``None`` when the folder of the types has none.

    Both need a workplace of their own, since their run is under no other agent.
    """
    workflow = catalog.workflow_of_server(JOINING_WORKFLOW)
    if workflow is None or workflow.reviewer is None:
        return None
    joins, checks = catalog.type(workflow.lead), catalog.type(workflow.reviewer)
    if joins is None or checks is None:
        return None
    joins, checks = fitted(joins, project), fitted(checks, project)
    if joins.workplace != "own" or checks.workplace != "own":
        return None
    return Crew(catalog, workflow, joins, checks)


async def why_not(data: Transaction, run: Run) -> tuple[ResultReason, str] | None:
    """Say why the end of such a run keeps the result out, or ``None`` when it does not.

    The words of the agent come with it.
    """
    outcome = await outcome_of(data, run)
    if run.purpose == RunPurpose.JOINING:
        reason = why_not_joined(outcome)
    else:
        match outcome:
            case Checked(verdict="yes"):
                reason = None
            case Checked(verdict="no"):
                reason = ResultReason.REFUSED
            case Checked():
                reason = ResultReason.UNSURE
            case _:
                reason = ResultReason.NOT_FINISHED
    if reason is None:
        return None
    return reason, shortened(await last_words(data, run.id), MAX_SAID)


async def enter_joining(
    data: Transaction, crew: Crew, thread: Thread, line: list[Run], begins_at: str
) -> Effect:
    """Enter the run that brings the work of a thread together with the start.

    ``begins_at`` holds the work, and maybe an earlier start.
    """
    work = work_of(line)
    task = _JOIN.format(work=begins_at if work is None else work.commit)
    return await _enter(
        data, crew, thread, line, RunPurpose.JOINING, task=task, begins_at=begins_at
    )


def check_task(
    joined: str,
    work: str,
    start: str,
    files: tuple[str, ...],
    *,
    more: bool,
    in_doubt: bool,
) -> str:
    """Write the task of the run that checks. ``more`` says that ``files`` is cut."""
    what = [_NOT_RUN] if in_doubt else []
    if files:
        what.append(_ON_ITS_OWN.format(files=_named(files, more=more)))
    return _CHECK.format(joined=joined, work=work, start=start, what="\n".join(what))


def _named(files: tuple[str, ...], *, more: bool) -> str:
    lines: list[str] = []
    size = 0
    for name in files:
        line = f"  - {name}"
        size += len(line) + 1
        if size > _MAX_NAMED:
            more = True
            break
        lines.append(line)
    return "\n".join([*lines, _MORE_FILES] if more else lines)


async def enter_check(
    data: Transaction,
    crew: Crew,
    thread: Thread,
    line: list[Run],
    joined: str,
    start: str,
    files: tuple[str, ...],
    *,
    more: bool,
    in_doubt: bool,
) -> Effect:
    """Enter the run that checks what an agent made of the work and the start."""
    work = work_of(line)
    task = check_task(
        joined,
        (None if work is None else work.commit) or joined,
        start,
        files,
        more=more,
        in_doubt=in_doubt,
    )
    return await _enter(
        data, crew, thread, line, RunPurpose.CHECK, task=task, begins_at=joined
    )


async def _enter(
    data: Transaction,
    crew: Crew,
    thread: Thread,
    line: list[Run],
    purpose: RunPurpose,
    *,
    task: str,
    begins_at: str,
) -> Effect:
    run_id, joins = uuid4(), purpose == RunPurpose.JOINING
    kind = crew.joins if joins else crew.checks
    project = await data.projects.one(thread.project_id)
    root = first_agent(crew.catalog, run_id, task, kind, project)
    if joins:
        root = replace(root, workflow=crew.workflow)
    elif root.workplace is not None:
        # Nothing that the second agent changes counts.
        place = root.workplace.model_copy(update={"keeps_work": False})
        root = replace(root, workplace=place)
    run = NewRun(
        id=run_id,
        task=task,
        state=RunState.WAITING,
        entered_by=Author.SERVER,
        thread_id=thread.id,
        place=len(line) + 1,
        purpose=purpose,
    )
    # A run that failed before the work was confirmed holds nothing up any more.
    await data.threads.release(thread.id)
    await add_run(data, run, root)
    await data.runs.set_start(run_id, None, begins_at, None)
    begun = await begin_waiting(data, thread.project_id, before_others=thread.id)
    return Effect(others=begun if run_id in begun else (*begun, run_id))

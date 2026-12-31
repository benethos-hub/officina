"""Let an agent make a request to merge for a confirmed result.

That is for a project that names the product at its remote. Its threads start at a
branch there, so nothing here can move it. The agent pushes the commit of the result and
makes the request. Requests do not wait for each other, since none of them changes where
the next one begins.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from uuid import uuid4

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
    address_of_request,
)
from benethos_officina_common.states import (
    Author,
    NoticeReason,
    ResultReason,
    ResultState,
    RunPurpose,
    RunState,
)
from benethos_officina_common.texts import cut_name
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.bringing_in import (
    outcome_of,
    server_for_requests,
    work_of,
)
from benethos_officina_server.domain.catalog import REQUEST_WORKFLOW, Catalog
from benethos_officina_server.domain.copies import fitted, lasting_name
from benethos_officina_server.domain.runs.first_agents import add_run, first_agent
from benethos_officina_server.domain.runs.joining import MAX_SAID
from benethos_officina_server.domain.runs.line import Effect, begin_waiting
from benethos_officina_server.domain.runs.live import Change
from benethos_officina_server.domain.runs.notices import last_words, tell_of_result
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.shared.records import NewRun, Project, Run, Thread
from benethos_officina_server.shared.results import MadeRequest

# Why there is no request, for the coordinator.
WHY_NO_REQUEST = {
    ResultReason.NO_AGENT: "There is no type of agent that makes a request to merge.",
    ResultReason.NOT_FINISHED: "The agent that was to make the request to merge did not"
    " finish.",
    ResultReason.NO_REQUEST: "The Git server shows no request to merge for the result.",
    ResultReason.NOT_PUSHED: "The branch at the Git server is not at the commit of the"
    " result.",
    ResultReason.REMOTE_SILENT: "The Git server did not answer.",
}

# The judge of its commands reads it too. It lets a push through that the task asks for.
_TASK = """\
The result of this thread is confirmed. {what}

- The result is the commit {commit}. You have it checked out. Push this commit and no \
other.
- The branch for it at origin is {branch}.
- {target}

Change no file and commit nothing."""
_REQUEST = "Push it to origin, and open a request to merge there with the push."
_PUSH = "Push its branch to origin. A person opens the request to merge there."


async def hand_out_requests(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    git_server: GitServer,
    waiting: list[Thread],
) -> Effect:
    """Enter a run for each confirmed result that waits. The project is locked.

    A thread whose copies are not closed yet is not among them.
    """
    effect = Effect()
    crew = _crew_of(catalog, project)
    for thread in waiting:
        line = await data.runs.of_thread(thread.id)
        work = work_of(line)
        if work is None or work.commit is None:
            await data.threads.end_result(thread.id, ResultState.NOTHING)
        elif crew is None:
            await data.threads.set_result_commit(thread.id, work.commit)
            why = ResultReason.NO_AGENT
            effect = effect.with_other(await _fail(data, catalog, thread, work, why))
        else:
            await data.threads.set_result_commit(thread.id, work.commit)
            await data.threads.end_result(thread.id, ResultState.REQUESTING)
            request = _request_for(project, git_server, thread, line, work.commit)
            effect = effect.with_other(await _enter(data, crew, thread, line, request))
        effect = effect.with_other(_changed(thread))
    return effect


async def request_for_run(
    data: Transaction, project: Project | None, run: Run
) -> RequestToMerge | None:
    """Say what the agent of such a run is to make.

    Return ``None`` for any other run, and when the project names no product any more.
    """
    if run.purpose != RunPurpose.REQUEST_TO_MERGE or run.start_commit is None:
        return None
    thread = None if run.thread_id is None else await data.threads.one(run.thread_id)
    git_server = None if project is None else server_for_requests(project)
    if project is None or git_server is None or thread is None:
        return None
    line = await data.runs.of_thread(thread.id)
    return _request_for(project, git_server, thread, line, run.start_commit)


async def after_request(
    data: Transaction, catalog: Catalog, thread: Thread, run: Run
) -> Effect:
    """Store what became of a request to merge at the end of its run.

    What the worker says is held against the project as it is now. It looked at the
    remote that the project had when the turn began. An answer without an address does
    not say which one that was. So none counts once the project got another one.
    """
    if thread.result is None or thread.result.state != ResultState.REQUESTING:
        return Effect()
    project = await data.projects.one(thread.project_id)
    outcome = await outcome_of(data, run)
    if not isinstance(outcome, Requested):
        why = ResultReason.NOT_FINISHED
    elif outcome.missing is not None:
        why = ResultReason(outcome.missing)
    elif (
        project is None
        or not _fits(project, run, outcome)
        or await data.project_steps.changed_since(project.id, "remote", run.opened_at)
    ):
        at_github = project is not None and project.git_server == GitServer.GITHUB
        why = ResultReason.NOT_PUSHED if at_github else ResultReason.NO_REQUEST
    elif outcome.number is None or outcome.address is None:
        await data.threads.end_result(thread.id, ResultState.PUSHED)
        return _changed(thread)
    else:
        made = MadeRequest(outcome.number, outcome.address)
        await data.threads.end_result(
            thread.id, ResultState.REQUESTED, request_to_merge=made
        )
        return _changed(thread)
    said = shortened(await last_words(data, run.id), MAX_SAID)
    effect = await _fail(data, catalog, thread, run, why, said)
    return effect.with_other(_changed(thread))


def _fits(project: Project, run: Run, outcome: Requested) -> bool:
    """Say whether a request holds the result and lies at the remote of today."""
    if project.remote is None or project.git_server is None:
        return False
    if outcome.commit != run.start_commit:
        return False
    if project.git_server == GitServer.GITHUB:
        return outcome.number is None and outcome.address is None
    return outcome.number is not None and outcome.address == address_of_request(
        project.git_server, project.remote, outcome.number
    )


async def _fail(
    data: Transaction,
    catalog: Catalog,
    thread: Thread,
    run: Run,
    reason: ResultReason,
    said: str = "",
) -> Effect:
    """Store why there is no request and tell the coordinator. The thread stays closed.

    There is nothing to do in the thread. A person can ask for it once more.
    """
    await data.threads.end_result(
        thread.id, ResultState.NOT_REQUESTED, None, reason, said or None
    )
    why = f"{WHY_NO_REQUEST[reason]} {_AGAIN}\n{said}".strip()
    told = await tell_of_result(
        data, catalog, thread, run, why, NoticeReason.NOT_REQUESTED
    )
    return Effect(others=told)


_AGAIN = (
    "The thread stays closed. A person can ask for the request once more on its page."
)


@dataclass(frozen=True)
class _Crew:
    """Who makes a request."""

    catalog: Catalog
    project: Project
    workflow: Workflow
    kind: AgentType


def _crew_of(catalog: Catalog, project: Project) -> _Crew | None:
    """Return who makes the requests of a project, or ``None`` when nobody can.

    It works alone, whatever its type says, and nothing that it changes counts.
    """
    workflow = catalog.workflow_of_server(REQUEST_WORKFLOW)
    kind = None if workflow is None else catalog.type(workflow.lead)
    if workflow is None or kind is None:
        return None
    kind = fitted(kind, project)
    if not kind.remote or kind.workplace != "own":
        return None
    kind = kind.model_copy(update={"spawns": (), "keeps_work": False})
    return _Crew(catalog, project, workflow, kind)


def _request_for(
    project: Project,
    git_server: GitServer,
    thread: Thread,
    line: list[Run],
    commit: str,
) -> RequestToMerge:
    return RequestToMerge(
        git_server=git_server,
        commit=commit,
        target=project.start_branch or _fetched_from(line),
        branch=thread.branch or lasting_name(project, thread),
        title=cut_name(thread.title),
    )


def _fetched_from(line: list[Run]) -> str | None:
    """Return the branch of the remote that the work of a thread began from.

    That is what the remote named as its own then. The newest run that saw it counts.
    """
    seen = [one.remote_branch for one in line if one.remote_branch is not None]
    return seen[-1] if seen else None


async def _enter(
    data: Transaction,
    crew: _Crew,
    thread: Thread,
    line: list[Run],
    request: RequestToMerge,
) -> Effect:
    run_id = uuid4()
    if request.target is None:
        target = "It is to come into the branch that origin names as its own."
    else:
        target = f"It is to come into the branch {request.target}."
    task = _TASK.format(
        what=_PUSH if request.git_server == GitServer.GITHUB else _REQUEST,
        commit=request.commit,
        branch=request.branch,
        target=target,
    )
    root = first_agent(crew.catalog, run_id, task, crew.kind, crew.project)
    run = NewRun(
        id=run_id,
        task=task,
        state=RunState.WAITING,
        entered_by=Author.SERVER,
        thread_id=thread.id,
        place=len(line) + 1,
        purpose=RunPurpose.REQUEST_TO_MERGE,
    )
    # A run that failed before the work was confirmed holds nothing up any more.
    await data.threads.release(thread.id)
    await add_run(data, run, replace(root, workflow=crew.workflow))
    await data.runs.set_start(run_id, None, request.commit, None)
    begun = await begin_waiting(data, thread.project_id, before_others=thread.id)
    return Effect(others=begun if run_id in begun else (*begun, run_id))


def _changed(thread: Thread) -> Effect:
    change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
    return Effect(changes=(change,))

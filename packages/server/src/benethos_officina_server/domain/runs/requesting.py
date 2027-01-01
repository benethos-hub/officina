"""Let an agent make a request to merge for a confirmed result.

That is for a project that names the product at its remote. Its threads start at a
branch there, so nothing here can move it. The agent writes the text of the request. The
worker pushes the commit of the result with it, and that makes the request. Requests do
not wait for each other, since none of them changes where the next one begins.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final
from uuid import uuid4

from benethos_officina_common.descriptions.agent_types import AgentType, Tool
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.outcomes import Outcome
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
from benethos_officina_common.texts import cut_name, is_branch_name
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.bringing_in import (
    outcome_of,
    server_for_requests,
    work_of,
)
from benethos_officina_server.domain.catalog import REQUEST_WORKFLOW, Catalog
from benethos_officina_server.domain.copies import lasting_name
from benethos_officina_server.domain.runs.first_agents import add_run, first_agent
from benethos_officina_server.domain.runs.joining import MAX_SAID
from benethos_officina_server.domain.runs.line import (
    Effect,
    begin_waiting,
    thread_changed,
)
from benethos_officina_server.domain.runs.notices import (
    last_words,
    tell_of_result,
    tell_what_became,
)
from benethos_officina_server.domain.runs.results_in_words import WHY_NO_REQUEST
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.results import MadeRequest, StoredResult
from benethos_officina_server.shared.runs import NewRun, Run

# It stays as it is when the project loses its product. The instructions of the worker
# say then that there is nothing to do.
_TASK = """\
The result of this thread is confirmed. When the project still names a Git server, \
{what}

- The confirmed commit is {commit}. You have it checked out.
- {about}

{end} That tool does the rest by itself. Change no file and make no commit."""
_REQUEST = "a request to merge it is made there."
_PUSH = "its branch goes there. A person makes the request to merge."
_END = (
    "Read the commits and end with `end_request_to_merge` and the text of the request."
)
_END_AT_GITHUB = "End with `end_request_to_merge` and an empty text."

# What the agent can use of the tools that its type names. Its text leaves the system,
# so it runs commands in its copy of the repository. A command sees no file of the
# project.
_TOOLS: Final[frozenset[Tool]] = frozenset({"run_command"})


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
            await data.results.set_state(thread.id, ResultState.NOTHING)
            effect = effect.with_other(await settled(data, catalog, thread))
            continue
        await data.results.set_commit(thread.id, work.commit)
        before = thread.taken_before
        if before is not None and await _is_there(data, project, before, work.commit):
            await data.results.set_state(
                thread.id,
                before.state,
                None,
                before.reason,
                before.said,
                before.request_to_merge,
            )
            effect = effect.with_other(await settled(data, catalog, thread))
            continue
        why = await _why_not_begun(data, project, git_server, thread, line)
        if why is not None or crew is None:
            why = why or ResultReason.NO_AGENT
            effect = effect.with_other(await _fail(data, catalog, thread, work, why))
        else:
            await data.results.set_state(thread.id, ResultState.REQUESTING)
            request = _request_for(project, git_server, thread, line, work.commit)
            effect = effect.with_other(await _enter(data, crew, thread, line, request))
        effect = effect.with_other(thread_changed(thread))
    return effect


async def settled(data: Transaction, catalog: Catalog, thread: Thread) -> Effect:
    """Tell the lists and the coordinator what became of a result."""
    told = await tell_what_became(data, catalog, thread.id)
    return Effect(others=told).with_other(thread_changed(thread))


async def _is_there(
    data: Transaction, project: Project, before: StoredResult, commit: str
) -> bool:
    """Say whether a commit went to the Git server of today with an earlier result.

    The thread was opened again since, and no run left more than that.
    """
    went = before.state == ResultState.PUSHED or before.request_to_merge is not None
    if not went or before.commit != commit:
        return False
    return not await _is_for_another(data, project, before)


async def _why_not_begun(
    data: Transaction,
    project: Project,
    git_server: GitServer,
    thread: Thread,
    line: list[Run],
) -> ResultReason | None:
    """Say why no run begins for a result, or ``None`` when one can."""
    if await _is_for_another(data, project, thread.result):
        return ResultReason.CONFIRMED_BEFORE
    if _is_refused(git_server, _target(project, line)):
        return ResultReason.TARGET_REFUSED
    return None


async def _is_for_another(
    data: Transaction, project: Project, result: StoredResult | None
) -> bool:
    """Say whether a result was confirmed before the project named its Git server.

    A push leaves the system. So a result goes only to the server that the project named
    when somebody confirmed it.
    """
    return result is not None and await data.project_steps.changed_since(
        project.id, result.asked_at, "remote", "git_server"
    )


async def request_for_run(
    data: Transaction, project: Project | None, run: Run
) -> RequestToMerge | None:
    """Say what the agent of such a run is to make.

    Return ``None`` for any other run, and when the project names no product or another
    server by now. A run can wait for a while before it begins.
    """
    if run.purpose != RunPurpose.REQUEST_TO_MERGE or run.start_commit is None:
        return None
    thread = await data.threads.one(run.thread_id)
    git_server = None if project is None else server_for_requests(project)
    if project is None or git_server is None or thread is None:
        return None
    if await _is_for_another(data, project, thread.result):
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
    why = await _why_none(data, project, run, outcome)
    if (
        why == ResultReason.NO_REQUEST
        and _named_in(outcome) is None
        and project is not None
        and server_for_requests(project) is not None
        and await _is_for_another(data, project, thread.result)
    ):
        # The worker was told of no request, so it pushed nothing.
        why = ResultReason.CONFIRMED_BEFORE
    made = _named_in(outcome)
    if why is None:
        state = ResultState.PUSHED if made is None else ResultState.REQUESTED
        await data.results.set_state(thread.id, state, request_to_merge=made)
        return await settled(data, catalog, thread)
    said = shortened(await last_words(data, run.id), MAX_SAID)
    before = made if why == ResultReason.MADE_BEFORE else None
    effect = await _fail(data, catalog, thread, run, why, said, before)
    return effect.with_other(thread_changed(thread))


def _named_in(outcome: Outcome | None) -> MadeRequest | None:
    if not isinstance(outcome, Requested):
        return None
    if outcome.number is None or outcome.address is None:
        return None
    return MadeRequest(outcome.number, outcome.address)


async def _why_none(
    data: Transaction, project: Project | None, run: Run, outcome: Outcome | None
) -> ResultReason | None:
    """Say why a run made no request, or ``None`` when it made one or pushed."""
    if not isinstance(outcome, Requested):
        return ResultReason.NOT_FINISHED
    if outcome.missing is not None and outcome.number is None:
        return ResultReason(outcome.missing)
    if (
        project is None
        or not _fits(project, run, outcome)
        or await data.project_steps.changed_since(project.id, run.opened_at, "remote")
    ):
        at_github = project is not None and project.git_server == GitServer.GITHUB
        return ResultReason.NOT_PUSHED if at_github else ResultReason.NO_REQUEST
    return None if outcome.missing is None else ResultReason(outcome.missing)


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
    made_before: MadeRequest | None = None,
) -> Effect:
    """Store why there is no request and tell the coordinator. The thread stays closed.

    There is nothing to do in the thread. ``made_before`` is the request that was there
    already.
    """
    await data.results.set_state(
        thread.id,
        ResultState.NOT_REQUESTED,
        None,
        reason,
        said or None,
        request_to_merge=made_before,
    )
    there = "" if made_before is None else f"Its address is {made_before.address}. "
    project = await data.projects.one(thread.project_id)
    next_step = f"{there}The thread stays closed.{_way_to_ask(project, reason)}"
    why = f"{WHY_NO_REQUEST[reason]} {next_step}\n{said}".strip()
    told = await tell_of_result(
        data, catalog, thread, run, why, NoticeReason.NOT_REQUESTED
    )
    return Effect(others=told)


def _way_to_ask(project: Project | None, reason: ResultReason) -> str:
    """Say that a person can ask for the request, where the project lets one do so."""
    if reason == ResultReason.MADE_BEFORE:
        # It is there. Asking makes no other one.
        return ""
    if project is None or server_for_requests(project) is None:
        return " The project names no Git server any more."
    return " A person can ask for the request on its page."


@dataclass(frozen=True)
class _Crew:
    """Who makes a request."""

    catalog: Catalog
    project: Project
    workflow: Workflow
    kind: AgentType


def _crew_of(catalog: Catalog, project: Project) -> _Crew | None:
    """Return who makes the requests of a project, or ``None`` when nobody can.

    It works alone, whatever its type says. It has no network, no memory, no skills and
    no tool for the files of the project. Nothing that it changes
    counts. The worker pushes at its end, so the run works with the remote of the
    project. No command of the agent reaches that one, and its type need not name it.
    """
    workflow = catalog.workflow_of_server(REQUEST_WORKFLOW)
    kind = None if workflow is None else catalog.type(workflow.lead)
    if workflow is None or kind is None:
        return None
    if project.remote is None or kind.workplace != "own":
        return None
    kind = kind.model_copy(
        update={
            "tools": tuple(tool for tool in kind.tools if tool in _TOOLS),
            "spawns": (),
            "keeps_work": False,
            "remote": True,
            "network": False,
            "memory": "none",
            "skills": (),
        }
    )
    return _Crew(catalog, project, workflow, kind)


def _request_for(
    project: Project,
    git_server: GitServer,
    thread: Thread,
    line: list[Run],
    commit: str,
) -> RequestToMerge:
    target = _target(project, line)
    return RequestToMerge(
        git_server=git_server,
        commit=commit,
        # A person can take the branch of the project away while the agent works. The
        # worker asks the remote then, and it checks the name itself.
        target=target if is_branch_name(target) else None,
        branch=thread.branch or lasting_name(project, thread),
        title=cut_name(thread.title),
    )


def _is_refused(git_server: GitServer, target: str | None) -> bool:
    """Say whether a command is not to hold the name. At GitHub none holds it."""
    if git_server == GitServer.GITHUB or target is None:
        return False
    return not is_branch_name(target)


def _target(project: Project, line: list[Run]) -> str | None:
    """Return the branch to merge into, or ``None`` when the remote has to name it.

    Without one of the project it is the branch of the remote that the work began from,
    as the newest run saw it.
    """
    seen = [one.remote_branch for one in line if one.remote_branch is not None]
    return project.start_branch or (seen[-1] if seen else None)


async def _enter(
    data: Transaction,
    crew: _Crew,
    thread: Thread,
    line: list[Run],
    request: RequestToMerge,
) -> Effect:
    run_id = uuid4()
    at_github = request.git_server == GitServer.GITHUB
    if at_github:
        about = f"The branch there gets the name {request.branch}."
    else:
        target = request.target or "that the Git server names as its own"
        about = f"The request asks to merge it into the branch {target}."
    task = _TASK.format(
        what=_PUSH if at_github else _REQUEST,
        commit=request.commit,
        about=about,
        end=_END_AT_GITHUB if at_github else _END,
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

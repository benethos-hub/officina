"""What an agent works on: a workplace, a folder that it reads, or nothing."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from benethos_officina_common.descriptions.agent_types import (
    CHANGING_TOOLS,
    FILE_TOOLS,
    PROJECT_FILE_TOOLS,
    AgentType,
    Tool,
)
from benethos_officina_common.messaging.turns import Remote, Source, Workplace
from benethos_officina_common.states import (
    AgentState,
    FilePlace,
    RunPurpose,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.records import (
    Agent,
    Project,
    Run,
    StoredTask,
    Thread,
)

# In bytes. Larger files belong in the files of the project. A repository that a
# person brought has no limit.
_LARGEST_FILE = 10_000_000


async def source_for(data: Transaction, task: StoredTask) -> Source | None:
    """Return what the worker of a task gets of the repository of the run.

    The task to close a copy moves the branch of the thread only for an agent that
    finished and has not reported its branch. Work of one that failed or was
    stopped stays in a branch of its own.
    """
    source = await source_of(data, task.run_id)
    if source is None or task.kind != "close_copy":
        return source
    agents = await data.agents.of_run(task.run_id)
    agent = next(one for one in agents if one.id == task.agent_id)
    if agent.state == AgentState.FINISHED and agent.branch is None:
        return source
    return source.model_copy(update={"thread_branch": None})


async def source_of(data: Transaction, run_id: UUID) -> Source | None:
    """Return the repository of a run and where in it the run starts.

    Return ``None`` when it has no project, or one without a repository. A run of the
    console gets none either when the project names no papers, and neither does one that
    writes a directory.
    """
    project, run = await data.projects.of_run(run_id), await data.runs.one(run_id)
    if project is None or project.repository is None or run is None:
        return None
    if run.purpose == RunPurpose.DIRECTORY:
        return None
    if not project.papers and await is_in_console(data, run):
        return None
    remote = None
    if project.remote is not None:
        remote = Remote(address=project.remote, branch=project.start_branch)
    branch = None
    # Once a worker has looked up the commit, no branch counts any more.
    if run.start_commit is None:
        branch = await left_in_thread(data, project, run)
        if branch is None and remote is None:
            branch = project.start_branch
    return Source(
        repository=project.repository,
        branch=branch,
        commit=run.start_commit,
        # What brings a result in counts only once it is in.
        thread_branch=(
            await _branch_of_thread(data, project, run) if run.purpose is None else None
        ),
        remote=remote,
        # Once a run has started there, a folder that is missing is a loss. An empty
        # one in its place would hide that.
        make=project.makes_repository and not await data.runs.any_started(project.id),
        largest_file=_LARGEST_FILE if project.makes_repository else None,
        start_branch=project.start_branch,
    )


def files_folder_of(project: Project) -> str | None:
    """Return the folder of the files of a project, when they lie on a disk.

    The id keeps the folders of two projects apart that had the same name. A worker
    finds the folder by it, also when the project has another name since.
    """
    if project.files_at == FilePlace.SERVER:
        return None
    return f"{project.name}_{project.id}"


async def is_in_console(data: Transaction, run: Run) -> bool:
    """Say whether a run belongs to the console of its project."""
    thread = None if run.thread_id is None else await data.threads.one(run.thread_id)
    return thread is not None and thread.kind == ThreadKind.CONSOLE


async def _branch_of_thread(
    data: Transaction, project: Project, run: Run
) -> str | None:
    """Return the lasting name of the branch of a thread, when it gets one.

    A thread whose branch is there keeps its name, whatever the pattern says today.
    A person reads the names. The ids keep two projects or threads apart whose names
    are the same at different times.
    """
    if not project.lasting_branches or run.thread_id is None:
        return None
    thread = await data.threads.one(run.thread_id)
    if thread is None or await is_in_console(data, run):
        return None
    return thread.branch or lasting_name(project, thread)


def lasting_name(project: Project, thread: Thread) -> str:
    """Return the name that the branch of a thread gets when it is to last."""
    return f"officina/{project.name}_{project.id}/{thread.short}_{thread.id}"


async def left_in_thread(data: Transaction, project: Project, run: Run) -> str | None:
    """Return the branch in which the thread of a run left its work, if any.

    That is the branch of the thread. Without one it is the branch that the last
    run before it left.
    """
    if run.thread_id is None or run.place is None:
        return None
    thread = await data.threads.one(run.thread_id)
    if project.lasting_branches and thread is not None and thread.branch is not None:
        return thread.branch
    before = (await data.runs.of_thread(run.thread_id))[: run.place - 1]
    left = [
        one.branch for one in before if one.branch is not None and one.purpose is None
    ]
    return left[-1] if left else None


class NoWorkplaceAboveError(Exception):
    """An agent is to work in the workplace of its parent, and there is none."""


def fitted(kind: AgentType, project: Project | None) -> AgentType:
    """Return a type as an agent of a project gets it.

    It works with a remote only when the project has one. Without a repository, folders
    and links there is nothing to read for an agent that has no workplace. Behind a link
    can be source code. A run without a project has no files of a project either.
    """
    if project is None:
        kind = _without(kind, PROJECT_FILE_TOOLS)
    if project is None or project.remote is None:
        kind = kind.model_copy(update={"remote": False})
    if has_repository(project) or kind.workplace != "none":
        return kind
    if project is not None and (
        project.folders or (project.links and "read_page" in kind.tools)
    ):
        return _without(kind, CHANGING_TOOLS)
    return _without(kind, FILE_TOOLS)


def _without(kind: AgentType, left_out: Collection[Tool]) -> AgentType:
    tools = tuple(tool for tool in kind.tools if tool not in left_out)
    return kind.model_copy(update={"tools": tools})


def has_repository(project: Project | None) -> bool:
    """Say whether a run works on a repository. One without a project does not."""
    return project is not None and project.repository is not None


def workplace_for(
    kind: AgentType,
    agent_id: UUID,
    parent: Agent | None,
    start: str | None = None,
    *,
    has_copy: bool = True,
) -> Workplace | None:
    """Return the workplace of a new agent, or ``None`` when it gets none.

    The copy in one of its own comes from the copy of the parent, when that has one.
    ``start`` is the commit with which it begins in place of the usual one. Without
    ``has_copy`` a workplace of its own holds no copy. The type says whether the work
    in one of its own counts. Raise ``NoWorkplaceAboveError``.
    """
    above = None if parent is None else parent.workplace
    match kind.workplace:
        case "none":
            return None
        case "own":
            origin = above.owner if has_copy and above and above.has_copy else None
            return Workplace(
                owner=agent_id,
                has_copy=has_copy,
                origin=origin,
                start=start,
                keeps_work=kind.keeps_work,
            )
        case "parent":
            if above is None:
                raise NoWorkplaceAboveError(kind.name)
            return above

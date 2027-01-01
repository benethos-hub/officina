"""The server keeps where a run starts and what it left in the repository."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.event_data import (
    BranchStoredData,
    ThreadBranchData,
)
from benethos_officina_common.messaging.events import BranchStored
from benethos_officina_common.messaging.turns import (
    Briefing,
    CloseCopy,
    CopyClosed,
    NothingToDo,
    Remote,
    RemoteState,
    RemoveReadingCopy,
    Source,
    StartFound,
    StartKept,
    Task,
)
from benethos_officina_common.states import RunState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.copies import source_of
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given

ONE, TWO = "0a" * 20, "0b" * 20
Work = Callable[[UUID], Awaitable[Any]]


@pytest.fixture
async def project(projects: Projects) -> Project:
    # A branch to start from is set later on, which the API asks for.
    return await projects.enter(
        "parking", makes_repository=True, start_branch="team/next"
    )


@pytest.fixture
async def thread(project: Project, threads: Threads) -> UUID:
    return (await threads.open(project.id, "Count cars", None)).id


def _source(
    project: Project,
    branch: str | None,
    commit: str | None = None,
    remote: Remote | None = None,
    start_branch: str | None = "team/next",
    make: bool = True,
) -> Source:
    return given(
        Source,
        repository=project.repository,
        branch=branch,
        commit=commit,
        thread_branch=None,
        remote=remote,
        make=make,
        largest_file=None if remote else 10_000_000,
        start_branch=start_branch,
    )


@pytest.fixture
def left(events: Events) -> Callable[..., Awaitable[None]]:
    """Report a branch that the first agent of a run left."""

    async def left(
        family: Any,
        branch: str,
        commit: str,
        origin: UUID | None = None,
        thread: ThreadBranchData | None = None,
    ) -> None:
        data = BranchStoredData(
            branch=branch, commit=commit, origin=origin, thread=thread
        )
        frame = family._frame(family.root)
        await events.take(BranchStored(**frame, data=data))

    return left


async def test_the_first_worker_sets_the_start_of_a_run(
    project: Project,
    thread: UUID,
    threads: Threads,
    work: Work,
    turns: Turns,
    published: list[Task],
    stored_runs: StoredRuns,
) -> None:
    run_id = await threads.enter(thread, "a")
    family = await work(run_id)
    assert published[-1].source == _source(project, "team/next")
    found = StartFound(
        agent_id=family.root, turn=1, branch="team/next", commit=ONE, remote=None
    )
    for one in (found, found.model_copy(update={"branch": None, "commit": TWO})):
        assert await turns.start_found(one) == StartKept(commit=ONE)
    run = await stored_runs.run(run_id)
    assert (run.start_branch, run.start_commit) == ("team/next", ONE)
    assert (run.remote_branch, run.remote_commit) == (None, None)
    # A child that begins later starts at the same commit.
    await family.spawn("one")
    await family.new_tasks()
    assert published[-1].source == _source(project, None, ONE, make=False)

    for stale in (
        found.model_copy(update={"turn": 2}),
        found.model_copy(update={"agent_id": uuid4()}),
    ):
        assert await turns.start_found(stale) == TurnOver()


async def test_a_run_starts_at_the_remote_of_its_project(
    threads: Threads,
    projects: Projects,
    work: Work,
    left: Callable[..., Awaitable[None]],
    turns: Turns,
    published: list[Task],
    stored_runs: StoredRuns,
) -> None:
    address = "https://git.example/team/parking"
    project = await projects.enter("cloned", remote=address, start_branch="team/next")
    thread = (await threads.open(project.id, "Count cars", None)).id
    remote = Remote(address=address, branch="team/next")
    run_id = await threads.enter(thread, "a")
    family = await work(run_id)
    # No branch of the folder of the worker is named.
    assert published[-1].source == _source(project, None, remote=remote)
    state = RemoteState(branch="team/next", commit=TWO)
    await turns.start_found(
        StartFound(
            agent_id=family.root,
            turn=1,
            branch="team/next",
            commit=TWO,
            remote=state,
        )
    )
    run = await stored_runs.run(run_id)
    assert (run.start_commit, run.remote_branch, run.remote_commit) == (
        TWO,
        "team/next",
        TWO,
    )
    # The next run goes on with what this one left, and knows the remote too.
    await left(family, "officina/one", ONE)
    await family.finish(family.root)
    await work(await threads.enter(thread, "b"))
    assert published[-1].source == _source(project, "officina/one", remote=remote)


async def test_a_run_starts_at_the_last_branch_that_a_run_left(
    project: Project,
    thread: UUID,
    threads: Threads,
    work: Work,
    left: Callable[..., Awaitable[None]],
    database: Database,
    stored_runs: StoredRuns,
) -> None:
    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    family = await work(first)
    # What went into the copy of another agent is not in the repository.
    await left(family, "inner", TWO, origin=family.root)
    await left(family, "one", ONE)
    await left(family, "beside", TWO)
    await family.finish(family.root)
    run = await stored_runs.run(first)
    assert (run.branch, run.commit) == ("one", ONE)
    family = await work(second)
    await family.finish(family.root)
    async with database.transaction() as data:
        assert await source_of(data, third) == _source(project, "one")


async def test_a_run_without_a_repository_has_no_source(
    projects: Projects, threads: Threads, chats: Chats, database: Database
) -> None:
    project = await projects.enter("reading")
    thread = await threads.open(project.id, "Read", None)
    chat = await chats.begin("b")
    ids = [await threads.enter(thread.id, "a"), (await chats.runs(chat.id))[0].id]
    async with database.transaction() as data:
        assert [await source_of(data, one) for one in ids] == [None, None]


async def test_a_repository_is_made_until_a_run_has_started_there(
    projects: Projects,
    threads: Threads,
    work: Work,
    turns: Turns,
    database: Database,
) -> None:
    project = await projects.enter("fees", makes_repository=True)
    lines = [await threads.open(project.id, title, None) for title in "ab"]
    first, second = [await threads.enter(line.id, "Go.", "engineer") for line in lines]
    family = await work(first)
    begun = await family.begin(family.root)
    assert begun.largest_file == 10_000_000

    async def sources() -> list[Source]:
        async with database.transaction() as data:
            found = [await source_of(data, one) for one in (first, second)]
        return [one for one in found if one is not None]

    # Two workers that begin at once both hear it.
    for source in await sources():
        assert (source.repository, source.make) == (project.repository, True)
        assert source.largest_file == 10_000_000
    await turns.start_found(
        StartFound(
            agent_id=family.root,
            turn=begun.turn,
            branch="main",
            commit=ONE,
            remote=None,
        )
    )
    assert [one.make for one in await sources()] == [False, False]
    # A clone can be made again at any time, and it has no limit.
    address = "https://git.example/team/parking"
    project = await projects.enter("parking", remote=address)
    thread = await threads.open(project.id, "Count", None)
    first = await threads.enter(thread.id, "Go.")
    family = await work(first)
    begun = await family.begin(family.root)
    await turns.start_found(
        StartFound(
            agent_id=family.root,
            turn=begun.turn,
            branch="main",
            commit=ONE,
            remote=RemoteState(branch="main", commit=ONE),
        )
    )
    source = (await sources())[0]
    assert (source.make, source.largest_file) == (True, None)


async def test_who_plans_and_who_works_hear_that_there_is_no_repository(
    projects: Projects, threads: Threads, work: Work
) -> None:
    for repository in (None, "Parking"):
        lacks = repository is None
        project = await projects.enter(
            repository or "reading", makes_repository=not lacks
        )
        (console,) = await threads.of_project(project.id)
        family = await work(await threads.enter(console.id, "Build it."))
        plans = await family.begin(family.root)
        assert plans.console is not None
        said = "The project has no repository." in plans.console.overview
        assert said == lacks
        thread = await threads.open(project.id, "Build", None)
        family = await work(await threads.enter(thread.id, "Build it.", "engineer"))
        works = await family.begin(family.root)
        assert works.lacks_repository == lacks
        assert works.spawns


async def test_an_agent_without_a_project_lacks_nothing(
    chats: Chats, work: Work
) -> None:
    (run,) = await chats.runs((await chats.begin("Read.")).id)
    family = await work(run.id)
    assert not (await family.begin(family.root)).lacks_repository


async def test_the_files_of_a_run_are_removed_once_it_has_ended(
    thread: UUID,
    projects: Projects,
    threads: Threads,
    runs: Runs,
    work: Work,
    tasks: Tasks,
    to_remove: list[RemoveReadingCopy],
) -> None:
    async def removed() -> list[UUID]:
        to_remove.clear()
        await tasks.publish()
        return [one.run_id for one in to_remove]

    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    family = await work(first)
    assert await removed() == []
    await family.finish(family.root)
    assert await removed() == [first]
    assert await removed() == []
    # A run that is stopped had them too, and one that never began had none.
    family = await work(second)
    await runs.stop(second)
    await runs.take_out(third)
    assert await removed() == [second]
    # A worker can have made them after that. The task of its turn comes again then.
    to_remove.clear()
    assert await family.begin(family.root) == NothingToDo()
    await tasks.publish()
    assert [one.run_id for one in to_remove] == [second]
    # Without a repository there were none.
    project = await projects.enter("reading")
    other = await threads.open(project.id, "Read", None)
    family = await work(await threads.enter(other.id, "a"))
    await family.finish(family.root)
    assert await removed() == []


async def test_a_later_run_learns_where_the_work_lies_that_it_begins_with(
    thread: UUID,
    threads: Threads,
    work: Work,
    left: Callable[..., Awaitable[None]],
    database: Database,
) -> None:
    async def record_of(family: Any) -> str:
        briefing = await family.begin(family.root)
        assert isinstance(briefing, Briefing)
        return briefing.record or ""

    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    family = await work(first)
    await family.finish(family.root)
    family = await work(second)
    # The first run left no work.
    assert "branch" not in await record_of(family)
    await left(family, "two", TWO)
    await family.finish(family.root)
    async with database.transaction() as data:
        # A name from the time when the project had lasting ones does not count.
        await data.threads.set_branch(thread, "work/count-cars")
    begins = (
        "The thread has the title: Count cars\nThe work of its runs lies in the branch"
        " two, which stays as it is. This run begins with that work, in a new branch"
        " that the system makes. Nobody has to create one or switch to one. An agent"
        " finds the work in its copy, so a task for another agent names no branch to"
        " work on.\n\nRun 1, finished."
    )
    assert (await record_of(await work(third))).startswith(begins)


async def test_a_thread_keeps_its_lasting_branch_once_it_moved(
    projects: Projects,
    threads: Threads,
    work: Work,
    left: Callable[..., Awaitable[None]],
    database: Database,
) -> None:
    project = await projects.enter(
        "parking", makes_repository=True, lasting_branches=True
    )
    thread = (await threads.open(project.id, "Count cars", None)).id
    lasting = f"officina/parking_{project.id}/count-cars_{thread}"

    async def start_of(run_id: UUID) -> str | None:
        async with database.transaction() as data:
            source = await source_of(data, run_id)
        assert source is not None
        assert source.thread_branch == lasting
        return source.branch

    first, second, third = [await threads.enter(thread, one) for one in "abc"]
    assert await start_of(first) is None
    family = await work(first)
    in_use = ThreadBranchData(branch=lasting, outcome="in_use")
    await left(family, "one", ONE, thread=in_use)
    await family.finish(family.root)
    # Until the branch of the thread moved, the one of the run counts.
    assert (await threads.one(thread)).branch is None
    assert await start_of(second) == "one"
    family = await work(second)
    # Every agent of the run learns where the work goes.
    await family.spawn("a")
    (child,) = await family.children()
    for agent in (family.root, child):
        briefing = await family.begin(agent)
        assert isinstance(briefing, Briefing)
        assert briefing.thread_branch == lasting
        assert lasting not in (briefing.record or "")
    beside, moved = [
        ThreadBranchData(branch=lasting, outcome=outcome)
        for outcome in ("beside", "moved")
    ]
    await left(family, "two", TWO, thread=beside)
    await left(family, "three", ONE, thread=moved)
    await family.finish(family.root)
    assert (await threads.one(thread)).branch == lasting
    assert await start_of(third) == lasting
    family = await work(third)
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert briefing.record is not None
    assert f"The work of its runs lies in the branch {lasting}.\n" in briefing.record
    # The name stays, also when a new thread would get one of another form.
    older = "work/count-cars"
    async with database.transaction() as data:
        await data.threads.set_branch(thread, older)
    lasting = older
    assert await start_of(third) == older
    fourth = await threads.enter(thread, "d")
    await family.finish(family.root)
    family = await work(fourth)
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    # The agent hears the name that the worker moves.
    assert briefing.thread_branch == older
    assert f"The work of its runs lies in the branch {older}.\n" in briefing.record
    # Without the setting the thread goes on from the branches of its runs.
    await projects.change(project.id, lasting_branches=False)
    async with database.transaction() as data:
        assert await source_of(data, third) == _source(
            project, "two", start_branch=None
        )


@pytest.fixture
async def lasting(projects: Projects, threads: Threads) -> UUID:
    """A thread whose branch has a lasting name."""
    project = await projects.enter(
        "parking", makes_repository=True, lasting_branches=True
    )
    return (await threads.open(project.id, "Count", None)).id


@pytest.mark.parametrize("reported", [True, False])
async def test_a_task_to_close_a_copy_moves_the_branch_only_for_new_work(
    reported: bool,
    lasting: UUID,
    threads: Threads,
    work: Work,
    left: Callable[..., Awaitable[None]],
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
) -> None:
    project_id = (await threads.one(lasting)).project_id
    name = f"officina/parking_{project_id}/count_{lasting}"
    family = await work(await threads.enter(lasting, "a", "engineer"))
    if reported:
        in_use = ThreadBranchData(branch=name, outcome="in_use")
        await left(family, "one", ONE, thread=in_use)
    await family.finish(family.root)
    await tasks.publish()
    (task,) = to_close
    assert task.source is not None
    assert task.source.thread_branch == (None if reported else name)
    if not reported:
        moved = ThreadBranchData(branch=name, outcome="moved")
        data = BranchStoredData(branch="one", commit=ONE, origin=None, thread=moved)
        await closing.closed(
            given(CopyClosed, task=task.id, owner=family.root, branch=data, kept=None)
        )
        assert (await threads.one(lasting)).branch == name


@pytest.mark.parametrize("end", ["fail", "stop"])
async def test_no_run_starts_at_the_work_of_an_agent_that_did_not_finish(
    end: str,
    lasting: UUID,
    threads: Threads,
    runs: Runs,
    work: Work,
    tasks: Tasks,
    to_close: list[CloseCopy],
    closing: Closing,
    database: Database,
    stored_runs: StoredRuns,
) -> None:
    first, second, third = [
        await threads.enter(lasting, one, "engineer") for one in "abc"
    ]
    family = await work(first)
    if end == "stop":
        await runs.stop(first)
    else:
        await family.fail(family.root)
    await tasks.publish()
    (task,) = to_close
    assert task.source is not None
    assert task.source.thread_branch is None
    # The next run begins once the copy is closed.
    await threads.go_on(lasting)
    assert (await stored_runs.run(second)).state == RunState.WAITING
    data = BranchStoredData(branch="leftover", commit=TWO, origin=None, thread=None)
    await closing.closed(
        given(CopyClosed, task=task.id, owner=family.root, branch=data, kept=None)
    )
    next_one = await work(second)
    await next_one.finish(next_one.root)
    await tasks.publish()
    await closing.closed(
        given(
            CopyClosed,
            task=to_close[-1].id,
            owner=next_one.root,
            branch=None,
            kept=None,
        )
    )
    assert (await stored_runs.run(first)).branch is None
    assert (await threads.one(lasting)).branch is None
    async with database.transaction() as opened:
        source = await source_of(opened, third)
    assert source is not None
    assert source.branch is None
    # Its branch is not forgotten.
    (agent,) = await stored_runs.agents(first)
    assert agent.branch == "leftover"
    last = await work(third)
    briefing = await last.begin(last.root)
    assert "did not finish lies in: leftover\n" in briefing.record

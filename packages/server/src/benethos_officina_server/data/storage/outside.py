"""Find the threads whose work is not in the branch that new threads start from."""

from __future__ import annotations

from sqlalchemy import Subquery, and_, exists, or_, select

from benethos_officina_common.states import (
    ResultState,
    RunState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.tables import projects, runs, threads

# What became of a result that is on its way, that is there or that never was.
_SETTLED = (
    ResultState.WAITING,
    ResultState.JOINING,
    ResultState.BROUGHT_IN,
    ResultState.NOTHING,
)


def threads_outside() -> Subquery:
    """Select those threads with their projects.

    A closed thread counts when a run of it finished and left a commit. It can have been
    closed before anything was kept about results. An open one counts when its result
    stayed out. Only projects that move the branch have such threads.
    """
    left_work = exists().where(
        runs.c.thread_id == threads.c.id,
        runs.c.state == RunState.FINISHED,
        runs.c.commit.is_not(None),
        runs.c.purpose.is_(None),
    )
    state = threads.c.result_state
    closed = and_(
        threads.c.state == ThreadState.CLOSED,
        or_(state.is_(None), state.not_in(_SETTLED)),
    )
    open_again = and_(threads.c.state == ThreadState.OPEN, state == ResultState.BESIDE)
    moves = and_(
        projects.c.repository.is_not(None),
        projects.c.remote.is_(None),
        or_(projects.c.moves_start, projects.c.makes_repository),
    )
    return (
        select(threads.c.id, threads.c.project_id)
        .join(projects, projects.c.id == threads.c.project_id)
        .where(threads.c.kind == ThreadKind.WORK, moves)
        .where(or_(closed, open_again), left_work)
        .subquery()
    )

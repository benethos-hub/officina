"""Find the threads whose work is not in the branch that new threads start from."""

from __future__ import annotations

from sqlalchemy import ColumnElement, Subquery, and_, exists, not_, or_, select

from benethos_officina_common.states import (
    ResultState,
    RunState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.projects import moves_start
from benethos_officina_server.data.storage.results import OF_NOW
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.results import thread_results
from benethos_officina_server.data.storage.tables.threads import runs, threads

# What became of a result that is there or that never was.
_IN = (ResultState.BROUGHT_IN, ResultState.NOTHING)
# The same, or it is on its way.
_SETTLED = (ResultState.WAITING, ResultState.JOINING, *_IN)


def is_outside() -> ColumnElement[bool]:
    """Say whether a thread is one of them. Its project and its result are in the query.

    A closed thread counts when it left work. An open one counts when its result stayed
    out. Only projects that move the branch have such threads.
    """
    state = thread_results.c.state
    closed = and_(threads.c.state == ThreadState.CLOSED, state.not_in(_SETTLED))
    open_again = and_(threads.c.state == ThreadState.OPEN, state == ResultState.BESIDE)
    return and_(moves_start(), or_(closed, open_again), left_work())


def left_work() -> ColumnElement[bool]:
    """Say whether a run of a thread finished and left a commit.

    The work of a thread is what ``work_of`` in ``domain/bringing_in.py`` finds. What
    came into the start before the thread was opened again does not count.
    """
    earlier = thread_results.alias()
    is_in = exists().where(
        earlier.c.thread_id == runs.c.thread_id,
        earlier.c.counts_to >= runs.c.place,
        earlier.c.state.in_(_IN),
    )
    return exists().where(
        runs.c.thread_id == threads.c.id,
        runs.c.state == RunState.FINISHED,
        runs.c.commit.is_not(None),
        runs.c.purpose.is_(None),
        not_(is_in),
    )


def threads_outside() -> Subquery:
    """Select those threads with their projects."""
    return (
        select(threads.c.id, threads.c.project_id)
        .join(projects, projects.c.id == threads.c.project_id)
        .join(thread_results, OF_NOW)
        .where(threads.c.kind == ThreadKind.WORK, is_outside())
        .subquery()
    )

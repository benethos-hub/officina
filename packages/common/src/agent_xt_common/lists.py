"""What the HTTP API answers for a list with filters."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from agent_xt_common.api import Thread
from agent_xt_common.states import Author, RunState, ThreadStanding


class LastRun(BaseModel):
    """The run at the end of the line of a thread."""

    id: UUID
    place: int
    state: RunState
    opened_at: datetime


class ThreadInPage(Thread):
    """A thread with what a list of threads says about it."""

    standing: ThreadStanding
    # How many runs it has, and how many of them wait in its line.
    runs: int
    in_line: int
    # Whether one of them is at work.
    working: bool
    last_run: LastRun | None
    # How many questions and commands wait for a person.
    questions: int
    commands: int
    # Its branch with a lasting name, or the last one that a run of it left.
    work_branch: str | None


class ThreadsByState(BaseModel):
    """How many threads each filter for the state would show."""

    every: int
    open: int
    closed: int
    working: int
    waiting: int


class ThreadsByOpener(BaseModel):
    """How many threads each filter for who opened them would show."""

    every: int
    person: int
    coordinator: int


class ThreadPage(BaseModel):
    """Some of the threads of a project, the one that was opened last first."""

    threads: list[ThreadInPage]
    # Whether older ones follow. The id of the last one here asks for them.
    older: bool
    # Each group counts under the other filters that were given, and not its own.
    by_state: ThreadsByState
    by_opener: ThreadsByOpener


# The server opens no thread for work.
Opener = Literal[Author.PERSON, Author.COORDINATOR]
ThreadsInPage = Annotated[int, Field(ge=1, le=100)]

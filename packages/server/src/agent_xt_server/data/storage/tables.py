"""The tables of the database as the newest revision leaves them."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

projects = Table(
    "projects",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("instructions", Text, nullable=False),
    # The name of a folder that every worker knows, and no path.
    Column("repository", Text),
    Column("start_branch", Text),
    # Whether each of its threads gets a branch with a lasting name.
    Column("lasting_branches", Boolean, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint("name", name="projects_name"),
)

threads = Table(
    "threads",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="threads_project"),
        nullable=False,
    ),
    Column("title", Text, nullable=False),
    # It is part of the name of its branch.
    Column("short", Text, nullable=False),
    Column("state", Text, nullable=False),
    # The run that failed or was stopped, while those behind it wait for a person.
    # It has no foreign key, since the runs refer to the threads.
    Column("held_by", Uuid),
    # Its branch with a lasting name, once a run has left work there.
    Column("branch", Text),
    Column(
        "opened_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint("project_id", "short", name="threads_short_of_project"),
)

runs = Table(
    "runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("task", Text, nullable=False),
    Column("state", Text, nullable=False),
    # A run that belongs to no thread has neither.
    Column("thread_id", Uuid, ForeignKey("threads.id", name="runs_thread")),
    Column("place", BigInteger),
    # Where it started in the repository of its project.
    Column("start_branch", Text),
    Column("start_commit", Text),
    # The first branch with work that an agent of it finished there.
    Column("branch", Text),
    Column("commit", Text),
    Column(
        "opened_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint("thread_id", "place", name="runs_place_in_thread"),
)

agents = Table(
    "agents",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("run_id", Uuid, ForeignKey("runs.id", name="agents_run"), nullable=False),
    Column("parent_id", Uuid, ForeignKey("agents.id", name="agents_parent")),
    # Everything that makes the type, as its file said it at the time.
    Column("type", JSONB, nullable=False),
    # The workflow that it leads, in the same way.
    Column("workflow", JSONB(none_as_null=True)),
    # What its commands have to pass, in the same way.
    Column("check", JSONB(none_as_null=True)),
    # The agent that its working copy was made for, which can be itself, and the
    # one whose copy that was made from.
    Column("copy_owner", Uuid, ForeignKey("agents.id", name="agents_copy_owner")),
    Column("copy_origin", Uuid, ForeignKey("agents.id", name="agents_copy_origin")),
    Column("task", Text, nullable=False),
    Column("state", Text, nullable=False),
    # The number of the newest turn and whether it is still going on.
    Column("turn", BigInteger, nullable=False),
    Column("turn_open", Boolean, nullable=False),
    # The id of the request that began the newest turn.
    Column("turn_request", Uuid),
    # How many turns in a row began and never ended.
    Column("lost_turns", BigInteger, nullable=False),
    # Why the newest turn began or, between two turns, why the next one will.
    Column("went_on", Text),
    Column("input_tokens", BigInteger, nullable=False),
    Column("output_tokens", BigInteger, nullable=False),
    # What it asks the level above, until the answer is there.
    Column("question", Text),
    # The branch with the work that it did in a copy of its own.
    Column("branch", Text),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        # Not the time of the transaction. Agents of one get different ones.
        server_default=func.clock_timestamp(),
    ),
    Index("agents_of_run", "run_id", "created_at"),
)

steps = Table(
    "steps",
    metadata,
    Column(
        "agent_id", Uuid, ForeignKey("agents.id", name="steps_agent"), primary_key=True
    ),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("turn", BigInteger, nullable=False),
    # The server does not look inside.
    Column("message", LargeBinary, nullable=False),
)

tasks = Table(
    "tasks",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "agent_id", Uuid, ForeignKey("agents.id", name="tasks_agent"), nullable=False
    ),
    # Whether it asks for a turn of the agent, to close its working copy or to
    # remove what its run was given to read.
    Column("kind", Text, nullable=False),
    # A task ends when a turn that it began has ended, or its copy is closed.
    # Nobody waits for the end of the third kind.
    Column("ended", Boolean, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Column("published_at", DateTime(timezone=True)),
    Index("tasks_of_agent", "agent_id"),
    Index(
        "tasks_to_publish",
        "created_at",
        postgresql_where=Column("published_at").is_(None),
    ),
)

calls = Table(
    "calls",
    metadata,
    Column(
        "agent_id", Uuid, ForeignKey("agents.id", name="calls_agent"), primary_key=True
    ),
    Column("step", BigInteger, primary_key=True, autoincrement=False),
    Column("call_id", Text, primary_key=True),
    # The child that it waits for. A question waits for the level above.
    Column("child_id", Uuid, ForeignKey("agents.id", name="calls_child")),
    # Both are missing until the result is there.
    Column("outcome", Text),
    Column("result", Text),
    # A command that waits for a person, and what the judge said about it.
    Column("command", Text),
    Column("reason", Text),
    # At most one call waits for an agent.
    Index(
        "calls_waiting_for_child",
        "child_id",
        unique=True,
        postgresql_where=Column("outcome").is_(None),
    ),
)

person_messages = Table(
    "person_messages",
    metadata,
    # The order in which the agent gets them.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column("id", Uuid, nullable=False),
    Column(
        "agent_id",
        Uuid,
        ForeignKey("agents.id", name="person_messages_agent"),
        nullable=False,
    ),
    Column("text", Text, nullable=False),
    Column("time", DateTime(timezone=True), nullable=False),
    # Missing while it waits. Then a step of the agent holds it, or the agent came
    # to its end before.
    Column("outcome", Text),
    UniqueConstraint("id", name="person_messages_id"),
    Index(
        "person_messages_waiting",
        "agent_id",
        "position",
        postgresql_where=Column("outcome").is_(None),
    ),
)

events = Table(
    "events",
    metadata,
    # Grows with every event. The browser asks for what comes after one.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column("id", Uuid, nullable=False),
    Column("run_id", Uuid, ForeignKey("runs.id", name="events_run"), nullable=False),
    Column(
        "agent_id", Uuid, ForeignKey("agents.id", name="events_agent"), nullable=False
    ),
    Column("turn", BigInteger, nullable=False),
    Column("seq", BigInteger, nullable=False),
    Column("time", DateTime(timezone=True), nullable=False),
    Column("kind", Text, nullable=False),
    Column("data", JSONB, nullable=False),
    Column(
        "received_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint("id", name="events_id"),
    UniqueConstraint("run_id", "agent_id", "seq", name="events_seq_of_agent"),
    Index("events_of_run", "run_id", "position"),
)

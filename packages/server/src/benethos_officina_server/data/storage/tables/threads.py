"""The tables of the threads, their runs and the agents in them."""

from __future__ import annotations

from typing import Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    LargeBinary,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_server.data.storage.tables.metadata import metadata

# The kinds of the event with which an agent finished or failed.
ENDS: Final = ("agent_finished", "agent_failed")

threads = Table(
    "threads",
    metadata,
    Column("id", Uuid, primary_key=True),
    # Missing for a chat, and for nothing else.
    Column("project_id", Uuid, ForeignKey("projects.id")),
    Column("title", Text, nullable=False),
    # It is part of the name of its branch.
    Column("short", Text, nullable=False),
    # Work, the console of the project, its upkeep, or a chat.
    Column("kind", Text, nullable=False),
    Column("opened_by", Text, nullable=False),
    # The users who opened and closed it.
    Column("opened_by_id", Uuid),
    Column("closed_by_id", Uuid),
    Column("state", Text, nullable=False),
    # The run behind which the others wait until somebody lets the line go on, and
    # why. It has no foreign key, since the runs refer to the threads.
    Column("held_by", Uuid),
    Column("held_for", Text),
    # When it left the chats for its project, and its last run until then.
    Column("from_chat_at", DateTime(timezone=True)),
    Column("from_chat_run", BigInteger),
    # How many runs of a console notices began since the last text of a person.
    Column("notice_runs", BigInteger, nullable=False),
    # Its branch with a lasting name, once a run has left work there.
    Column("branch", Text),
    # What became of its result, the commit that was to be brought in, the branch
    # that it was to go into, and when somebody asked for it.
    Column("result_state", Text),
    # Whether it was confirmed. A thread that was given up has none to take.
    Column("result_taken", Boolean),
    Column("result_commit", Text),
    Column("result_branch", Text),
    Column("result_asked_at", DateTime(timezone=True)),
    # The user who asked to bring it in.
    Column("result_asked_by_id", Uuid),
    # Why it stayed beside that branch or has no request to merge, and what the agent
    # said about it.
    Column("result_reason", Text),
    Column("result_said", Text),
    # The number and the address of its request to merge.
    Column("result_request_to_merge", JSONB(none_as_null=True)),
    Column(
        "opened_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    UniqueConstraint("project_id", "short"),
    CheckConstraint("(project_id IS NULL) = (kind = 'chat')", name="project_or_chat"),
    Index(
        "threads_console_key",
        "project_id",
        unique=True,
        postgresql_where=Column("kind") == "console",
    ),
    Index(
        "threads_upkeep_key",
        "project_id",
        unique=True,
        postgresql_where=Column("kind") == "upkeep",
    ),
)


runs = Table(
    "runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("task", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("entered_by", Text, nullable=False),
    # The users who entered it and who stopped it.
    Column("entered_by_id", Uuid),
    Column("stopped_by_id", Uuid),
    # A run that belongs to no thread has neither.
    Column("thread_id", Uuid, ForeignKey("threads.id")),
    Column("place", BigInteger),
    # Where it started in the repository of its project.
    Column("start_branch", Text),
    Column("start_commit", Text),
    # What the remote of its project pointed to then.
    Column("remote_branch", Text),
    Column("remote_commit", Text),
    # The first branch with work that an agent of it finished there.
    Column("branch", Text),
    Column("commit", Text),
    # What a run of a console leaves of itself for the later ones.
    Column("summary", Text),
    # A run that folds the summaries of a console up to this place into the summary of
    # the conversation, and that summary.
    Column("folds_to", BigInteger),
    # What a person who asked for it wants to keep.
    Column("keep", Text),
    # What a run is for that the server entered by itself.
    Column("purpose", Text),
    Column("conversation", Text),
    Column(
        "opened_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    UniqueConstraint("thread_id", "place"),
)


agents = Table(
    "agents",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("run_id", Uuid, ForeignKey("runs.id"), nullable=False),
    Column("parent_id", Uuid, ForeignKey("agents.id")),
    # Everything that makes the type, as its file said it at the time.
    Column("type", JSONB, nullable=False),
    # The workflow that it leads, in the same way.
    Column("workflow", JSONB(none_as_null=True)),
    # What its commands have to pass, in the same way.
    Column("check", JSONB(none_as_null=True)),
    # The agent that its workplace was made for, which can be itself, and the one whose
    # copy the copy there was made from.
    Column("copy_owner", Uuid, ForeignKey("agents.id")),
    Column("copy_origin", Uuid, ForeignKey("agents.id")),
    # Whether the workplace holds a copy of a repository.
    Column("has_copy", Boolean, nullable=False),
    # The commit with which the copy begins, when that is the work of another agent.
    Column("copy_start", Text),
    # Whether what changes in the workplace is stored as a branch.
    Column("copy_counts", Boolean, nullable=False),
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
    # Since when its provider gave no answer, when it goes on and who ended its pause.
    Column("paused_since", DateTime(timezone=True)),
    Column("goes_on_at", DateTime(timezone=True)),
    Column("went_on_by_id", Uuid),
    Column("input_tokens", BigInteger, nullable=False),
    Column("output_tokens", BigInteger, nullable=False),
    # The tokens of its newest request, and how many the context of its model holds.
    Column("context_tokens", BigInteger),
    Column("context_window", BigInteger),
    # The size at which its history is compacted next.
    Column("compacts_at", BigInteger),
    # A person asked to compact it: when, what to keep, and whether it has begun.
    Column("wish_id", Uuid),
    Column("wish_keep", Text),
    Column("wish_time", DateTime(timezone=True)),
    Column("wish_begun", Boolean, nullable=False, server_default=false()),
    Column("wish_by_id", Uuid),
    # What it asks the level above, until the answer is there.
    Column("question", Text),
    # The branch with the work that it did in a copy of its own, and its last commit.
    Column("branch", Text),
    Column("commit", Text),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        # Not the time of the transaction. Agents of one get different ones.
        server_default=func.clock_timestamp(),
    ),
    # An event names both. It also finds the agents of a run.
    UniqueConstraint("run_id", "id"),
)


steps = Table(
    "steps",
    metadata,
    Column("agent_id", Uuid, ForeignKey("agents.id"), primary_key=True),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("turn", BigInteger, nullable=False),
    # The server does not look inside.
    Column("message", LargeBinary, nullable=False),
    # Whether it belongs to a compaction or is the mark that one left.
    Column("sort", Text, nullable=False, server_default="message"),
)


tasks = Table(
    "tasks",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("agent_id", Uuid, ForeignKey("agents.id"), nullable=False),
    # Whether it asks for a turn of the agent, to close its working copy, to bring in
    # the result of its thread or to remove what its run was given to read.
    Column("kind", Text, nullable=False),
    # A task ends when a turn that it began has ended, its copy is closed or its
    # result has an outcome. Nobody waits for the end of the last kind.
    Column("ended", Boolean, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Column("published_at", DateTime(timezone=True)),
    Index(None, "agent_id"),
    Index(
        "tasks_to_publish_idx",
        "created_at",
        postgresql_where=Column("published_at").is_(None),
    ),
)


calls = Table(
    "calls",
    metadata,
    Column("agent_id", Uuid, ForeignKey("agents.id"), primary_key=True),
    Column("step", BigInteger, primary_key=True, autoincrement=False),
    Column("call_id", Text, primary_key=True),
    # The child that it waits for. A question waits for the level above.
    Column("child_id", Uuid, ForeignKey("agents.id")),
    # Both are missing until the result is there.
    Column("outcome", Text),
    Column("result", Text),
    # A command that waits for a person, and what the judge said about it.
    Column("command", Text),
    Column("reason", Text),
    # What an agent asked the level above.
    Column("question", Text),
    # The user who answered the question or decided on the command.
    Column("answered_by_id", Uuid),
    # At most one call waits for an agent.
    Index(
        "calls_open_child_key",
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
    Column("agent_id", Uuid, ForeignKey("agents.id"), nullable=False),
    Column("text", Text, nullable=False),
    Column("time", DateTime(timezone=True), nullable=False),
    # Missing while it waits. Then a step of the agent holds it, or the agent came
    # to its end before.
    Column("outcome", Text),
    # The user who wrote it.
    Column("by_id", Uuid),
    UniqueConstraint("id"),
    Index(
        "person_messages_waiting_idx",
        "agent_id",
        "position",
        postgresql_where=Column("outcome").is_(None),
    ),
)


notices = Table(
    "notices",
    metadata,
    # The order in which the coordinator gets them.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    # The run of the console that gets it.
    Column("run_id", Uuid, ForeignKey("runs.id"), nullable=False),
    # The thread that it tells of, and the run that ended there or asks.
    Column("thread_id", Uuid, ForeignKey("threads.id"), nullable=False),
    Column("about", Uuid, ForeignKey("runs.id"), nullable=False),
    Column("reason", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column(
        "time",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Index(None, "run_id", "position"),
)


answered_requests = Table(
    "answered_requests",
    metadata,
    # The three that a call of a tool is known by.
    Column("agent_id", Uuid, ForeignKey("agents.id"), primary_key=True),
    Column("step", BigInteger, primary_key=True, autoincrement=False),
    Column("call_id", Text, primary_key=True),
    # What was asked, and the whole answer. The same request gets it again.
    Column("request", JSONB, nullable=False),
    Column("answer", JSONB, nullable=False),
)


# This table grows most, so it has few keys: one for the events of a run in their order,
# and one for those of an agent.
events = Table(
    "events",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    # Grows with every event. The browser asks for what comes after one.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column("agent_id", Uuid, nullable=False),
    Column("seq", BigInteger, nullable=False),
    # It tells an event that is known from another one with the same number.
    Column("id", Uuid, nullable=False),
    Column("turn", BigInteger, nullable=False),
    Column("time", DateTime(timezone=True), nullable=False),
    Column("kind", Text, nullable=False),
    Column("data", JSONB, nullable=False),
    UniqueConstraint("agent_id", "seq"),
    # The run is the one of the agent.
    ForeignKeyConstraint(["run_id", "agent_id"], ["agents.run_id", "agents.id"]),
    # An agent finishes or fails once.
    Index(
        "events_end_key",
        "agent_id",
        unique=True,
        postgresql_where=Column("kind").in_(ENDS),
    ),
    Index(
        "events_skill_idx",
        text("(data ->> 'skill')"),
        "position",
        postgresql_where=text("kind = 'skill_load_ended'"),
    ),
)

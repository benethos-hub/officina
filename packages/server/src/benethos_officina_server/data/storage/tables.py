"""The tables of the database as the newest revision leaves them."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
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
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# A column whose name ends with ``by_id`` holds the user who did something. It is empty
# for what no person did and for what was done before the users were kept. The user can
# be removed later, so the column refers to no table.

projects = Table(
    "projects",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("instructions", Text, nullable=False),
    # The name of a folder that every worker knows, and no path.
    Column("repository", Text),
    # Whether the system makes that folder.
    Column("makes_repository", Boolean, nullable=False),
    Column("start_branch", Text),
    # The address of the repository at a Git server.
    Column("remote", Text),
    # The product that runs there.
    Column("git_server", Text),
    # Whether each of its threads gets a branch with a lasting name.
    Column("lasting_branches", Boolean, nullable=False),
    # Whether a confirmed result moves the branch that threads start from.
    Column("moves_start", Boolean, nullable=False),
    # The type of the agent in its console and its model. Without them the server
    # and the type say it.
    Column("coordinator", Text),
    Column("coordinator_model", Text),
    # Whether its console gets notices.
    Column("notices", Boolean, nullable=False),
    # How many of its threads work side by side at most.
    Column("threads_at_work", BigInteger, nullable=False),
    # The paths that its coordinator reads, as a list.
    Column("papers", JSONB, nullable=False),
    # Who confirms a result, and who answers a question of a thread.
    Column("results", Text, nullable=False),
    Column("questions", Text, nullable=False),
    # Who decides what enters its memory.
    Column("memory", Text, nullable=False),
    # The most characters of the pinned entries, and of the points of a thread that
    # come with a task. Then the size at which its archives count as full, in bytes.
    Column("pinned_size", BigInteger, nullable=False),
    Column("thread_points_size", BigInteger, nullable=False),
    Column("directory_size", BigInteger, nullable=False),
    Column("archive_size", BigInteger, nullable=False),
    # Where its files lie: at the server or on a disk.
    Column("files_at", Text, nullable=False),
    Column("folders", JSONB, nullable=False),
    Column("links", JSONB, nullable=False),
    # The names of the skills that it allows, or one text for all of them.
    Column("skills", JSONB, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    # An archived project takes no task, and its name is free.
    Column("archived_at", DateTime(timezone=True)),
    Index(
        "projects_name",
        "name",
        unique=True,
        postgresql_where=text("archived_at IS NULL"),
    ),
)

# What a person sets for all projects. It has one row at most.
settings_for_all = Table(
    "settings_for_all",
    metadata,
    Column("is_only", Boolean, primary_key=True),
    Column("writing_rules", Text, nullable=False),
    Column("answer_language", Text, nullable=False),
    # The values with which the form of a new project begins.
    Column("new_project", JSONB, nullable=False),
    # Who changed them last, and when.
    Column("by_id", Uuid),
    Column("changed_at", DateTime(timezone=True)),
    CheckConstraint("is_only", name="settings_for_all_only"),
)

credentials = Table(
    "credentials",
    metadata,
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="credentials_project"),
        primary_key=True,
    ),
    # What signs in at the remote, encrypted. The key is not in the database.
    Column("sealed", LargeBinary, nullable=False),
    # Who set it.
    Column("by_id", Uuid),
)

# What persons did with the projects themselves. It names what changed and no value.
project_changes = Table(
    "project_changes",
    metadata,
    Column("number", BigInteger, Identity(always=True), primary_key=True),
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="project_changes_project"),
        nullable=False,
    ),
    Column(
        "time",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Column("by_id", Uuid),
    Column("what", Text, nullable=False),
    # The names of what it was done with, such as fields, a link or a file, as a list.
    Column("about", JSONB, nullable=False),
    Index("project_changes_of_project", "project_id", "number"),
)

threads = Table(
    "threads",
    metadata,
    Column("id", Uuid, primary_key=True),
    # Missing for a chat, and for nothing else.
    Column("project_id", Uuid, ForeignKey("projects.id", name="threads_project")),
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
        "opened_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint("project_id", "short", name="threads_short_of_project"),
    CheckConstraint(
        "(project_id IS NULL) = (kind = 'chat')", name="threads_project_or_chat"
    ),
    Index(
        "threads_console_of_project",
        "project_id",
        unique=True,
        postgresql_where=Column("kind") == "console",
    ),
    Index(
        "threads_upkeep_of_project",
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
    Column("thread_id", Uuid, ForeignKey("threads.id", name="runs_thread")),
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
    # The agent that its workplace was made for, which can be itself, and the one whose
    # copy the copy there was made from.
    Column("copy_owner", Uuid, ForeignKey("agents.id", name="agents_copy_owner")),
    Column("copy_origin", Uuid, ForeignKey("agents.id", name="agents_copy_origin")),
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
    # Whether it belongs to a compaction or is the mark that one left.
    Column("sort", Text, nullable=False, server_default="message"),
)

tasks = Table(
    "tasks",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "agent_id", Uuid, ForeignKey("agents.id", name="tasks_agent"), nullable=False
    ),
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
    # What an agent asked the level above.
    Column("question", Text),
    # The user who answered the question or decided on the command.
    Column("answered_by_id", Uuid),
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
    # The user who wrote it.
    Column("by_id", Uuid),
    UniqueConstraint("id", name="person_messages_id"),
    Index(
        "person_messages_waiting",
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
    Column("run_id", Uuid, ForeignKey("runs.id", name="notices_run"), nullable=False),
    # The thread that it tells of, and the run that ended there or asks.
    Column(
        "thread_id",
        Uuid,
        ForeignKey("threads.id", name="notices_thread"),
        nullable=False,
    ),
    Column("about", Uuid, ForeignKey("runs.id", name="notices_about"), nullable=False),
    Column("reason", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column(
        "time",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Index("notices_of_run", "run_id", "position"),
)

answered_requests = Table(
    "answered_requests",
    metadata,
    # The three that a call of a tool is known by.
    Column(
        "agent_id",
        Uuid,
        ForeignKey("agents.id", name="answered_requests_agent"),
        primary_key=True,
    ),
    Column("step", BigInteger, primary_key=True, autoincrement=False),
    Column("call_id", Text, primary_key=True),
    # What was asked, and the whole answer. The same request gets it again.
    Column("request", JSONB, nullable=False),
    Column("answer", JSONB, nullable=False),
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
    Index(
        "events_of_skills",
        text("(data ->> 'skill')"),
        "position",
        postgresql_where=text("kind = 'skill_load_ended'"),
    ),
)

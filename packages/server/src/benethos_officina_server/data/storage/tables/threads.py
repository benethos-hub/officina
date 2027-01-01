"""The tables of the threads, their runs and the agents in them."""

from __future__ import annotations

from typing import Final, Literal, get_args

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
    and_,
    not_,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_common.messaging.events import WentOn
from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.messaging.tree import CallOutcome
from benethos_officina_common.messaging.turns import StepSort
from benethos_officina_common.states import (
    AgentState,
    Author,
    HeldFor,
    NoticeReason,
    ResultReason,
    ResultState,
    RunPurpose,
    RunState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.run_states import UNFINISHED
from benethos_officina_server.data.storage.tables.columns import (
    is_among,
    one_of,
    set_by_clock,
)
from benethos_officina_server.data.storage.tables.metadata import metadata
from benethos_officina_server.shared.agent_states import ENDED
from benethos_officina_server.shared.messages import MessageOutcome
from benethos_officina_server.shared.records import TaskKind

# The kinds of the event with which an agent finished or failed.
ENDS: Final = ("agent_finished", "agent_failed")
CatalogEntryKind = Literal["agent_type", "workflow", "check"]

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
    one_of("kind", ThreadKind, nullable=False),
    one_of("opened_by", Author, nullable=False),
    # The users who opened and closed it.
    Column("opened_by_user_id", Uuid, key="opened_by_id"),
    Column("closed_by_user_id", Uuid),
    one_of("state", ThreadState, nullable=False),
    # The run behind which the others wait until somebody lets the line go on, and
    # why. The runs refer to the threads, so the key is added after both are there.
    Column(
        "held_by_run_id", Uuid, ForeignKey("runs.id", use_alter=True), key="held_by"
    ),
    one_of("held_for", HeldFor),
    # When the coordinator found its result right, where a person confirms each one, and
    # the run of the console in which it did. An open thread waits for that person then.
    Column("checked_at", DateTime(timezone=True)),
    Column(
        "checked_in_run_id",
        Uuid,
        ForeignKey("runs.id", use_alter=True),
        key="checked_in",
    ),
    # When it left the chats for its project, and its last run until then.
    Column("moved_at", DateTime(timezone=True)),
    Column("moved_after_place", BigInteger),
    # How many runs of a console notices began since the last text of a person.
    Column("notice_runs", BigInteger, nullable=False),
    # Its branch with a lasting name, once a run has left work there.
    Column("branch", Text),
    set_by_clock("opened_at"),
    UniqueConstraint("project_id", "short"),
    CheckConstraint("(project_id IS NULL) = (kind = 'chat')", name="project_or_chat"),
    CheckConstraint("kind <> 'chat' OR opened_by_user_id IS NOT NULL", name="chat"),
    CheckConstraint(
        "(opened_by = 'person') = (opened_by_user_id IS NOT NULL)", name="user"
    ),
    CheckConstraint("(held_by_run_id IS NULL) = (held_for IS NULL)", name="held"),
    CheckConstraint(
        "(checked_at IS NULL) = (checked_in_run_id IS NULL)", name="checked"
    ),
    CheckConstraint("(moved_at IS NULL) = (moved_after_place IS NULL)", name="moved"),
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
    # The list of the threads of a project in its order.
    Index("threads_list_idx", "project_id", text("opened_at DESC"), "id"),
    # The chats of a user.
    Index(
        "threads_chats_idx", "opened_by_id", postgresql_where=Column("kind") == "chat"
    ),
)


# What became of the result of a thread. A thread gets one when it is closed. It loses
# it when it goes on with more work.
thread_results = Table(
    "thread_results",
    metadata,
    Column(
        "thread_id",
        Uuid,
        ForeignKey("threads.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    one_of("state", ResultState, nullable=False),
    # Whether it was confirmed. A thread that was given up has none to take.
    Column("taken", Boolean, nullable=False),
    # The user who confirmed it. Missing when the coordinator did.
    Column("confirmed_by_user_id", Uuid),
    # The commit that is to be brought in, and the branch that it is to go into.
    Column("commit", Text),
    Column("start_branch", Text),
    # Why it stayed beside that branch or has no request to merge, and what the agent
    # said about it.
    one_of("reason", ResultReason),
    Column("said", Text),
    # Its request to merge.
    Column("request_number", BigInteger),
    Column("request_address", Text),
    # When somebody asked for it the last time.
    set_by_clock("asked_at"),
    CheckConstraint(
        "(request_number IS NULL) = (request_address IS NULL)", name="request"
    ),
)


runs = Table(
    "runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("task", Text, nullable=False),
    one_of("state", RunState, nullable=False),
    one_of("entered_by", Author, nullable=False),
    # The users who entered it and who stopped it.
    Column("entered_by_user_id", Uuid, key="entered_by_id"),
    Column("stopped_by_user_id", Uuid),
    # Its thread and its place there, counted from 1.
    Column("thread_id", Uuid, ForeignKey("threads.id"), nullable=False),
    Column("place", BigInteger, nullable=False),
    # Where it started in the repository of its project.
    Column("start_branch", Text),
    Column("start_commit", Text),
    # What the remote of its project pointed to then.
    Column("remote_branch", Text),
    Column("remote_commit", Text),
    # The first branch with work that an agent of it finished there.
    Column("branch", Text),
    Column("commit", Text),
    # A run that folds sums up the conversation to this place for the later ones.
    Column("folds_to", BigInteger),
    # What a person who asked for it wants to keep.
    Column("keep", Text),
    # That summary, or the one that any other run of a console leaves of itself.
    Column("summary", Text),
    # What a run is for that the server entered by itself.
    one_of("purpose", RunPurpose),
    set_by_clock("opened_at"),
    UniqueConstraint("thread_id", "place"),
    CheckConstraint(
        "(entered_by = 'person') = (entered_by_user_id IS NOT NULL)", name="user"
    ),
    CheckConstraint("(branch IS NULL) = (commit IS NULL)", name="work"),
    CheckConstraint("keep IS NULL OR folds_to IS NOT NULL", name="keep"),
    # What is at work or waits in a line. Most runs have ended.
    Index(
        "runs_unfinished_idx",
        "thread_id",
        "place",
        postgresql_where=is_among("state", UNFINISHED),
    ),
)


# What agents began with of the catalog, as the files said it at the time. The same
# content stands here once, and nobody changes it.
catalog_entries = Table(
    "catalog_entries",
    metadata,
    # It is made from the kind and the content.
    Column("id", Uuid, primary_key=True),
    one_of("kind", get_args(CatalogEntryKind), nullable=False),
    # The name stands in the content too. The lists read it alone.
    Column("name", Text, nullable=False),
    Column("content", JSONB, nullable=False),
)


agents = Table(
    "agents",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("run_id", Uuid, ForeignKey("runs.id"), nullable=False),
    Column("parent_id", Uuid, ForeignKey("agents.id")),
    # Its type, the workflow that it leads, and what its commands have to pass.
    Column("type_id", Uuid, ForeignKey("catalog_entries.id"), nullable=False),
    Column("workflow_id", Uuid, ForeignKey("catalog_entries.id")),
    Column("check_id", Uuid, ForeignKey("catalog_entries.id")),
    # The agent that its workplace was made for, which can be itself, and the one whose
    # copy the copy there was made from.
    Column("workplace_owner_id", Uuid, ForeignKey("agents.id")),
    Column("workplace_origin_id", Uuid, ForeignKey("agents.id")),
    # Whether the workplace holds a copy of a repository.
    Column("workplace_has_copy", Boolean),
    # The commit with which the copy begins, when that is the work of another agent.
    Column("workplace_start_commit", Text),
    # Whether what changes in the workplace is stored as a branch.
    Column("workplace_keeps_work", Boolean),
    Column("task", Text, nullable=False),
    one_of("state", AgentState, nullable=False),
    # The number of the newest turn. It goes on as long as the agent works.
    Column("turn", BigInteger, nullable=False),
    # The id of the request that began the newest turn.
    Column("turn_request_id", Uuid),
    # How many turns in a row began and never ended.
    Column("lost_turns", BigInteger, nullable=False),
    # Why the newest turn began or, between two turns, why the next one will.
    one_of("went_on", get_args(WentOn)),
    # Why it got no answer from its model and since when, when it goes on by itself, and
    # who ended its pause.
    one_of("pause_reason", get_args(PauseReason)),
    Column("paused_at", DateTime(timezone=True)),
    Column("goes_on_at", DateTime(timezone=True)),
    Column("went_on_by_user_id", Uuid),
    Column("input_tokens", BigInteger, nullable=False),
    Column("output_tokens", BigInteger, nullable=False),
    # The tokens of its newest request, and how many the context of its model holds.
    Column("context_tokens", BigInteger),
    Column("context_window", BigInteger),
    # The size at which its history is compacted next.
    Column("compacts_at_tokens", BigInteger),
    # A person asked to compact it: when, what to keep, and whether it has begun.
    Column("wish_id", Uuid),
    Column("wish_keep", Text),
    Column("wish_asked_at", DateTime(timezone=True)),
    Column("wish_begun", Boolean),
    Column("wish_by_user_id", Uuid),
    # The branch with the work that it did in a copy of its own, and its last commit.
    Column("branch", Text),
    Column("commit", Text),
    set_by_clock("created_at"),
    # An event names both. It also finds the agents of a run.
    UniqueConstraint("run_id", "id"),
    # A run has one first agent.
    Index(
        "agents_root_key",
        "run_id",
        unique=True,
        postgresql_where=Column("parent_id").is_(None),
    ),
    # Those that are not at an end, and when a paused one goes on.
    Index(
        "agents_open_idx",
        "state",
        "goes_on_at",
        "id",
        postgresql_where=not_(is_among("state", ENDED)),
    ),
    CheckConstraint(
        "(pause_reason IS NULL) = (paused_at IS NULL)"
        " AND (state <> 'paused' OR pause_reason IS NOT NULL)"
        " AND (goes_on_at IS NOT NULL)"
        " = (state = 'paused' AND pause_reason = 'provider_away')",
        name="pause",
    ),
    # What to keep can be missing in a wish.
    CheckConstraint(
        "num_nulls(wish_id, wish_asked_at, wish_begun, wish_by_user_id) IN (0, 4)"
        " AND (wish_keep IS NULL OR wish_id IS NOT NULL)",
        name="wish",
    ),
    CheckConstraint("(branch IS NULL) = (commit IS NULL)", name="work"),
    # The origin and the commit can be missing in a workplace.
    CheckConstraint(
        "num_nulls(workplace_owner_id, workplace_has_copy, workplace_keeps_work)"
        " IN (0, 3) AND (workplace_owner_id IS NOT NULL"
        " OR num_nonnulls(workplace_origin_id, workplace_start_commit) = 0)",
        name="workplace",
    ),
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
    one_of("kind", get_args(StepSort), nullable=False, key="sort"),
    Index(
        "steps_marks_idx",
        "agent_id",
        "number",
        postgresql_where=Column("kind") == "mark",
    ),
)


tasks = Table(
    "tasks",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("agent_id", Uuid, ForeignKey("agents.id"), nullable=False),
    # Whether it asks for a turn of the agent, to close its working copy, to bring in
    # the result of its thread or to remove what its run was given to read.
    one_of("kind", get_args(TaskKind), nullable=False),
    # A task ends when a turn that it began has ended, its copy is closed or its
    # result has an outcome. Nobody waits for the end of the last kind.
    Column("ended", Boolean, nullable=False),
    set_by_clock("created_at"),
    Column("published_at", DateTime(timezone=True)),
    Index(None, "agent_id"),
    # Nearly every task has ended.
    Index(
        "tasks_open_idx",
        "kind",
        "published_at",
        postgresql_where=not_(Column("ended", Boolean)),
    ),
    Index(
        "tasks_to_publish_idx",
        "created_at",
        postgresql_where=and_(
            Column("published_at").is_(None), not_(Column("ended", Boolean))
        ),
    ),
)


calls = Table(
    "calls",
    metadata,
    Column("agent_id", Uuid, ForeignKey("agents.id"), primary_key=True),
    Column("step", BigInteger, primary_key=True, autoincrement=False),
    Column("call_id", Text, primary_key=True),
    # What it waits for: a child, the answer of the level above to a question, or the
    # verdict of a person on a command.
    Column("child_id", Uuid, ForeignKey("agents.id")),
    Column("question", Text),
    Column("command", Text),
    # What the judge said about the command.
    Column("reason", Text),
    # Both are missing until the result is there.
    one_of("outcome", get_args(CallOutcome)),
    Column("result", Text),
    # The user who answered the question or decided on the command.
    Column("answered_by_user_id", Uuid),
    CheckConstraint("num_nonnulls(child_id, question, command) = 1", name="one_thing"),
    CheckConstraint("(outcome IS NULL) = (result IS NULL)", name="ended"),
    # At most one call waits for an agent, and an agent asks one question at a time.
    Index(
        "calls_open_child_key",
        "child_id",
        unique=True,
        postgresql_where=Column("outcome").is_(None),
    ),
    Index(
        "calls_open_question_key",
        "agent_id",
        unique=True,
        postgresql_where=and_(
            Column("question").is_not(None), Column("outcome").is_(None)
        ),
    ),
    # What can wait for a person.
    Index(
        "calls_waiting_idx",
        "agent_id",
        postgresql_where=and_(
            Column("outcome").is_(None), Column("child_id").is_(None)
        ),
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
    Column("written_at", DateTime(timezone=True), nullable=False, key="time"),
    # Missing while it waits. Then a step of the agent holds it, or the agent came
    # to its end before.
    one_of("outcome", get_args(MessageOutcome)),
    # The user who wrote it.
    Column("by_user_id", Uuid),
    UniqueConstraint("id"),
    Index(None, "agent_id", "position"),
)


notices = Table(
    "notices",
    metadata,
    # The order in which the coordinator gets them.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    # The run of the console that gets it.
    Column("run_id", Uuid, ForeignKey("runs.id"), nullable=False),
    # The run that it tells of, which ended or asks.
    Column("about_run_id", Uuid, ForeignKey("runs.id"), nullable=False, key="about"),
    one_of("reason", NoticeReason, nullable=False),
    Column("text", Text, nullable=False),
    set_by_clock("created_at", key="time"),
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
    Column("number", BigInteger, nullable=False, key="seq"),
    # It tells an event that is known from another one with the same number.
    Column("id", Uuid, nullable=False),
    Column("turn", BigInteger, nullable=False),
    Column("happened_at", DateTime(timezone=True), nullable=False, key="time"),
    # No list is held for it. The contract of the events refuses an unknown one, and a
    # new one comes often.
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
        postgresql_where=is_among("kind", ENDS),
    ),
    Index(
        "events_skill_idx",
        text("(data ->> 'skill')"),
        "position",
        postgresql_where=text("kind = 'skill_load_ended'"),
    ),
)

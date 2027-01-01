"""The table of what became of the results of the threads."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Identity,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
)

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.data.storage.tables.columns import one_of, set_by_clock
from benethos_officina_server.data.storage.tables.metadata import metadata

# What became of the results of a thread. A thread gets one when it is closed. It loses
# it when it goes on with more work. One that was taken and arrived stays as an earlier
# one when the thread is opened again.
thread_results = Table(
    "thread_results",
    metadata,
    # The order in which they were asked for.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column(
        "thread_id",
        Uuid,
        ForeignKey("threads.id", ondelete="CASCADE"),
        nullable=False,
    ),
    # The place of the last run that an earlier one counts for. Missing for the result
    # of now.
    Column("counts_to_place", BigInteger, key="counts_to"),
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
    # A thread has one result of now, and one for each place.
    UniqueConstraint("thread_id", "counts_to", postgresql_nulls_not_distinct=True),
)

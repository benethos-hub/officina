"""Alembic runs this file for every command on the revisions."""

from __future__ import annotations

from alembic import context

from agent_xt_server.data.storage.tables import metadata

context.configure(
    connection=context.config.attributes["connection"], target_metadata=metadata
)
with context.begin_transaction():
    context.run_migrations()

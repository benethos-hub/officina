"""What the server reads and writes: PostgreSQL and the streams of NATS.

This layer decides nothing. ``storage`` is the only folder of the server that
imports SQLAlchemy and Alembic.
"""

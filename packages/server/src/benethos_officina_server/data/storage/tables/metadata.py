"""What every table of the database is entered in."""

from __future__ import annotations

from sqlalchemy import MetaData

# A column whose name ends with ``by_user_id`` holds the user who did something. It is
# empty for what no person did. The user can be removed later, so the column refers to
# no table.
metadata = MetaData(
    # PostgreSQL would choose the same names by itself. An index for a part of the rows
    # has a name of its own with the same ending.
    naming_convention={
        "pk": "%(table_name)s_pkey",
        "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
        "uq": "%(table_name)s_%(column_0_N_name)s_key",
        "ix": "%(table_name)s_%(column_0_N_name)s_idx",
        "ck": "%(table_name)s_%(constraint_name)s_check",
    }
)

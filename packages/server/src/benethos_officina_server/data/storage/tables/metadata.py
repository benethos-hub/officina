"""What every table of the database is entered in."""

from __future__ import annotations

from sqlalchemy import MetaData

# A column whose name ends with ``by_id`` holds the user who did something. It is empty
# for what no person did and for what was done before the users were kept. The user can
# be removed later, so the column refers to no table.
metadata = MetaData()

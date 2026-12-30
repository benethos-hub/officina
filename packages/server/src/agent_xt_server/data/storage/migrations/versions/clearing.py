"""Find what refers to a point, so that a clearing of the archives is quick."""

from __future__ import annotations

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

_INDEXES = {
    "points_by_corrected": "corrects",
    "points_by_successor": "replaced_by",
    "points_by_other": "against",
}


def upgrade() -> None:
    for name, column in _INDEXES.items():
        op.create_index(name, "points", [column])


def downgrade() -> None:
    for name in _INDEXES:
        op.drop_index(name, "points")

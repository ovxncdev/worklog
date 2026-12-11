"""add tasks (owner_id, completed_at) index

Revision ID: c41d7e9a2b60
Revises: 98a550ccac49
Create Date: 2026-12-07 23:51:12

The forecast counts a user's completions per day over the last eight weeks.
With this index PostgreSQL reads exactly those entries, in order, instead
of visiting every task the user has ever had.

It was left out of the first migration on purpose, so the forecast could be
benchmarked before and after it. The measurements and how to repeat them
are in docs/forecast-performance.md.

Plain CREATE INDEX takes a lock that blocks writes to the table while the
index is built. That is fine at this project's size. On a large, busy table
it would be CREATE INDEX CONCURRENTLY in a non-transactional migration.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c41d7e9a2b60"
down_revision: str | Sequence[str] | None = "98a550ccac49"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX_NAME = "ix_tasks_owner_id_completed_at"


def upgrade() -> None:
    op.create_index(INDEX_NAME, "tasks", ["owner_id", "completed_at"], unique=False)


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="tasks")

"""typed copies of unmapped columns, and their profile per report

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RECORD_TABLES = ("financial_records", "attendance_records", "project_tasks")


def upgrade() -> None:
    # Unmapped columns whose values are all numbers or all dates, normalised, so they can be
    # filtered by range and summed. `extra` keeps the original values.
    for table in RECORD_TABLES:
        op.add_column(
            table,
            sa.Column("extra_values", JSONB, nullable=False, server_default=sa.text("'{}'")),
        )
    # [{"header", "type", "options"}] for each unmapped column; NULL for reports saved before.
    op.add_column("reports", sa.Column("extra_fields", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("reports", "extra_fields")
    for table in RECORD_TABLES:
        op.drop_column(table, "extra_values")

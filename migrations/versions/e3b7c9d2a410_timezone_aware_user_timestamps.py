"""Store user timestamps as timezone-aware instants.

Revision ID: e3b7c9d2a410
Revises: d6f41a8c2b90
Create Date: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa


revision = "e3b7c9d2a410"
down_revision = "d6f41a8c2b90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing naive values were generated in UTC; preserve those instants.
    op.alter_column(
        "users",
        "created_at",
        type_=sa.DateTime(timezone=True),
        existing_type=sa.DateTime(timezone=False),
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )
    op.alter_column(
        "users",
        "updated_at",
        type_=sa.DateTime(timezone=True),
        existing_type=sa.DateTime(timezone=False),
        postgresql_using="updated_at AT TIME ZONE 'UTC'",
    )


def downgrade() -> None:
    # Convert to UTC before dropping timezone metadata.
    op.alter_column(
        "users",
        "created_at",
        type_=sa.DateTime(timezone=False),
        existing_type=sa.DateTime(timezone=True),
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )
    op.alter_column(
        "users",
        "updated_at",
        type_=sa.DateTime(timezone=False),
        existing_type=sa.DateTime(timezone=True),
        postgresql_using="updated_at AT TIME ZONE 'UTC'",
    )

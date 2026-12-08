"""create kio1_task_execution table

Revision ID: a1f4c9e2b7d0
Revises: 32cada3e7034
Create Date: 2026-12-03 16:45:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1f4c9e2b7d0"
down_revision: Union[str, Sequence[str], None] = "32cada3e7034"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the durable idempotency table for KIO1 orchestrator tasks."""
    op.create_table(
        "kio1_task_execution",
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("step_id", sa.String(length=128), nullable=False),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column(
            "response_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("idempotency_key"),
    )
    op.create_index(
        op.f("ix_kio1_task_execution_workflow_id"),
        "kio1_task_execution",
        ["workflow_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the durable idempotency table for KIO1 orchestrator tasks."""
    op.drop_index(
        op.f("ix_kio1_task_execution_workflow_id"),
        table_name="kio1_task_execution",
    )
    op.drop_table("kio1_task_execution")

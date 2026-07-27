"""add acceptance criteria to requirement

Revision ID: bd59dca296e5
Revises: 17052f641895
Create Date: 2026-07-27 13:08:17.906503

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bd59dca296e5'
down_revision: Union[str, Sequence[str], None] = '17052f641895'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('requirement', sa.Column('acceptance_criteria', sa.ARRAY(sa.Text()), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('requirement', 'acceptance_criteria')

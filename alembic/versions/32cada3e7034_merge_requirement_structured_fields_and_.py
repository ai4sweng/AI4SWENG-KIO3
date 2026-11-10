"""merge requirement structured fields and acceptance criteria

Revision ID: 32cada3e7034
Revises: 743ee0c1c62e, bd59dca296e5
Create Date: 2026-11-09 13:05:25.724498

"""

from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "32cada3e7034"
down_revision: Union[str, Sequence[str], None] = ("743ee0c1c62e", "bd59dca296e5")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass

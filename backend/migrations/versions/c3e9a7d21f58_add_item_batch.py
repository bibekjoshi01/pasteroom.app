"""add item batch

Revision ID: c3e9a7d21f58
Revises: b81f2c9e4a10
Create Date: 2026-12-23 16:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e9a7d21f58'
down_revision: Union[str, Sequence[str], None] = 'b81f2c9e4a10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable with no default: adding it is instant, existing rows aren't rewritten.
    op.add_column('items', sa.Column('batch_id', sa.Uuid(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('items', 'batch_id')

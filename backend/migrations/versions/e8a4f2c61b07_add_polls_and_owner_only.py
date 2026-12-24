"""add polls and the owner-only sharing setting

Revision ID: e8a4f2c61b07
Revises: c3e9a7d21f58
Create Date: 2026-12-24 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e8a4f2c61b07'
down_revision: Union[str, Sequence[str], None] = 'c3e9a7d21f58'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # A constant default: Postgres adds the column without rewriting the table.
    op.add_column('rooms', sa.Column('owner_only', sa.Boolean(), server_default=sa.false(), nullable=False))

    op.create_table(
        'polls',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('room_id', sa.Uuid(), nullable=False),
        sa.Column('author_id', sa.String(length=32), nullable=False),
        sa.Column('sender', sa.String(length=40), nullable=False),
        sa.Column('question', sa.String(length=200), nullable=False),
        sa.Column('multiple', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_polls_room_id'), 'polls', ['room_id'], unique=False)

    op.create_table(
        'poll_options',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('poll_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.SmallInteger(), nullable=False),
        sa.Column('text', sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(['poll_id'], ['polls.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'poll_id', name='poll_options_id_poll'),
        sa.UniqueConstraint('poll_id', 'position', name='poll_options_position'),
    )

    op.create_table(
        'poll_votes',
        sa.Column('option_id', sa.Uuid(), nullable=False),
        sa.Column('member_id', sa.String(length=32), nullable=False),
        sa.Column('poll_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['member_id'], ['room_members.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['option_id', 'poll_id'], ['poll_options.id', 'poll_options.poll_id'], ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(['poll_id'], ['polls.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('option_id', 'member_id'),
    )
    op.create_index('poll_votes_poll_member', 'poll_votes', ['poll_id', 'member_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('poll_votes_poll_member', table_name='poll_votes')
    op.drop_table('poll_votes')
    op.drop_table('poll_options')
    op.drop_index(op.f('ix_polls_room_id'), table_name='polls')
    op.drop_table('polls')
    op.drop_column('rooms', 'owner_only')

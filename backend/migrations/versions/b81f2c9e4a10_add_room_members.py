"""add room members (server-side, revocable tokens)

Revision ID: b81f2c9e4a10
Revises: d4c715e3b918
Create Date: 2026-12-23 19:10:00.000000

Tokens used to be HMAC-signed with SECRET_KEY. They are now random and looked
up here by hash, so tokens issued before this migration stop working: clients
get 401 and rejoin. Rooms live at most a few hours, so no transition is kept.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b81f2c9e4a10'
down_revision: Union[str, Sequence[str], None] = 'd4c715e3b918'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'room_members',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('room_id', sa.Uuid(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('is_owner', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_room_members_room_id_rooms'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_room_members')),
        sa.UniqueConstraint('token_hash', name=op.f('uq_room_members_token_hash')),
    )
    op.create_index(op.f('ix_room_members_room_id'), 'room_members', ['room_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_room_members_room_id'), table_name='room_members')
    op.drop_table('room_members')

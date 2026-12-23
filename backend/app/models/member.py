import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base


class RoomMember(Base):
    """One device's identity in a room, created when it creates or joins the room.

    The device holds a random token; we store only its SHA-256 hash, so a database
    leak doesn't hand out working tokens. Access lasts until the room expires or
    the member is revoked (Leave Room), and no app-wide signing key is involved.
    """

    __tablename__ = "room_members"

    # Random hex id. Items record it as their author_id.
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # ON DELETE CASCADE: members disappear with their room.
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Updated at most once a minute (see app.api.deps), for a future "who's online".
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Set by Leave Room: the token stops working, the row stays as a record.
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    room: Mapped["Room"] = relationship(back_populates="members")  # noqa: F821

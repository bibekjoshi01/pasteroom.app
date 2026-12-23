import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.limits import SENDER_MAX
from app.core.time import utcnow
from app.db.base import Base


class Item(Base):
    """Something shared in a room: a piece of text, or a file stored on disk."""

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("kind IN ('text', 'file')", name="kind"),
        # Each kind must carry its own data and nothing else's.
        CheckConstraint(
            "(kind = 'text' AND text IS NOT NULL AND file_name IS NULL)"
            " OR (kind = 'file' AND file_name IS NOT NULL AND file_size IS NOT NULL AND text IS NULL)",
            name="kind_fields",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # ON DELETE CASCADE: deleting a room deletes its items in the database too.
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    # Display name the sending device chose. Not an identity: anyone can type anything.
    sender: Mapped[str] = mapped_column(String(SENDER_MAX))
    # Member id from the sharer's signed token: the identity that may delete it.
    # NULL for items shared before member ids existed (only the owner can delete those).
    author_id: Mapped[str | None] = mapped_column(String(32))
    # Items shared together (text and files from one Share) carry the same id,
    # so the app shows them as one message. NULL = shared on its own.
    batch_id: Mapped[uuid.UUID | None] = mapped_column(default=None)

    text: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    content_type: Mapped[str | None] = mapped_column(String(255))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    room: Mapped["Room"] = relationship(back_populates="items")  # noqa: F821

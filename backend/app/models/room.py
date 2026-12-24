import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.limits import CODE_MAX_LENGTH, ROOM_NAME_MAX
from app.core.time import utcnow
from app.db.base import Base


class Room(Base):
    """A shared space. Devices that know its code (and password, if set) can use it."""

    __tablename__ = "rooms"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Public join code, lowercase letters and digits.
    code: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(ROOM_NAME_MAX))
    # scrypt hash; NULL means the room is public.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Indexed because the cleanup job searches by it.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # Set by the room's creator (its admin): only they may share. Everyone can
    # still see, copy, download and vote.
    owner_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    items: Mapped[list["Item"]] = relationship(  # noqa: F821
        back_populates="room", cascade="all, delete-orphan", passive_deletes=True
    )

    polls: Mapped[list["Poll"]] = relationship(  # noqa: F821
        back_populates="room", cascade="all, delete-orphan", passive_deletes=True
    )

    members: Mapped[list["RoomMember"]] = relationship(  # noqa: F821
        back_populates="room", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def is_protected(self) -> bool:
        return self.password_hash is not None

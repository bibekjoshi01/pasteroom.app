import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Workspace(Base):
    """A shared space that several devices join to sync content."""

    __tablename__ = "workspaces"

    # Internal identifier. Never shown to users.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    # Short public join code used in URLs and QR codes, e.g. localshare.app/k7m2xq9p.
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)

    # Set by the database, so the value is correct however the row is inserted.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

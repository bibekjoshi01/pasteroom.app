import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, ForeignKeyConstraint, Index, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.limits import POLL_OPTION_MAX, POLL_QUESTION_MAX, SENDER_MAX
from app.core.time import utcnow
from app.db.base import Base


class Poll(Base):
    """A question the room's creator asks; members vote on its options.

    Lives as long as its room: deleting the room deletes its polls (and their
    options and votes) in the database too.
    """

    __tablename__ = "polls"

    # The client picks it, so retrying a create (double click, flaky network)
    # can't make a second poll: the retry finds the first one.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(String(32))
    sender: Mapped[str] = mapped_column(String(SENDER_MAX))  # display name, like an item's
    question: Mapped[str] = mapped_column(String(POLL_QUESTION_MAX))
    multiple: Mapped[bool] = mapped_column(Boolean, default=False)  # may pick several options
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # NULL = open

    room: Mapped["Room"] = relationship(back_populates="polls")  # noqa: F821
    options: Mapped[list["PollOption"]] = relationship(
        back_populates="poll",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PollOption.position",
        lazy="selectin",
    )


class PollOption(Base):
    __tablename__ = "poll_options"
    __table_args__ = (
        UniqueConstraint("poll_id", "position", name="poll_options_position"),
        # Lets a vote's foreign key say "this option, of this poll" (see PollVote).
        UniqueConstraint("id", "poll_id", name="poll_options_id_poll"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    poll_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("polls.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)  # display order, from 0
    text: Mapped[str] = mapped_column(String(POLL_OPTION_MAX))

    poll: Mapped[Poll] = relationship(back_populates="options")


class PollVote(Base):
    """One member's choice of one option. A member has one row per option they picked.

    The primary key makes the same vote twice impossible, and the composite
    foreign key makes a vote for another poll's option impossible.
    """

    __tablename__ = "poll_votes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["option_id", "poll_id"], ["poll_options.id", "poll_options.poll_id"], ondelete="CASCADE"
        ),
        Index("poll_votes_poll_member", "poll_id", "member_id"),
    )

    option_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    member_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("room_members.id", ondelete="CASCADE"), primary_key=True
    )
    poll_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("polls.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

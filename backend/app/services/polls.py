"""Polls: the room's creator asks, members vote, the creator closes it.

Repeats and races are harmless by design:
- Creating: the client picks the poll's id. Sending the same create twice (a
  double click, a retry after a timeout) returns the poll the first one made.
- Voting: a vote is your whole answer and replaces the previous one, so
  sending it twice is the same as sending it once. The poll's row is locked
  while a vote is saved, so two votes from one member can't both land on a
  single-choice poll, and no vote can land after the poll is closed.
- Closing: closing a closed poll changes nothing.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.models.poll import Poll, PollOption, PollVote
from app.models.room import Room
from app.realtime import announce
from app.schemas.poll import PollCreate, PollOptionOut, PollOut
from app.services.items import Member, RoomGone, Viewer


class NotAllowed(Exception):
    """Only the room's creator can do this."""


class PollClosed(Exception):
    pass


class BadVote(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class TooManyPolls(Exception):
    pass


class PollIdTaken(Exception):
    """A client-chosen id that belongs to someone else's poll, or another room's."""


@dataclass
class PollView:
    """A poll with its votes, ready to show to any member."""

    poll: Poll
    # member id → the option ids they picked
    ballots: dict[str, set[uuid.UUID]] = field(default_factory=dict)


def to_out(view: PollView, viewer: Viewer) -> PollOut:
    poll = view.poll
    mine = view.ballots.get(viewer.id, set())
    visible = poll.closed_at is not None or viewer.is_owner or bool(mine)
    counts: dict[uuid.UUID, int] = defaultdict(int)
    for picked in view.ballots.values():
        for option_id in picked:
            counts[option_id] += 1
    return PollOut(
        id=poll.id,
        question=poll.question,
        multiple=poll.multiple,
        sender=poll.sender,
        options=[
            PollOptionOut(id=o.id, text=o.text, votes=counts[o.id] if visible else None) for o in poll.options
        ],
        voters=len(view.ballots),
        my_votes=[o.id for o in poll.options if o.id in mine],
        results_visible=visible,
        closed=poll.closed_at is not None,
        closed_at=poll.closed_at,
        created_at=poll.created_at,
        mine=poll.author_id == viewer.id,
        can_manage=viewer.is_owner,
    )


async def _views(db: AsyncSession, polls: Iterable[Poll]) -> list[PollView]:
    views = {p.id: PollView(p) for p in polls}
    if views:
        rows = await db.execute(
            select(PollVote.poll_id, PollVote.member_id, PollVote.option_id).where(PollVote.poll_id.in_(views))
        )
        for poll_id, member_id, option_id in rows:
            views[poll_id].ballots.setdefault(member_id, set()).add(option_id)
    return list(views.values())


async def load_view(db: AsyncSession, poll_id: uuid.UUID) -> PollView | None:
    """For the realtime dispatcher: one poll with its votes, or None if it's gone."""
    poll = await db.scalar(select(Poll).where(Poll.id == poll_id))
    return None if poll is None else (await _views(db, [poll]))[0]


async def list_polls(db: AsyncSession, member: Member) -> list[PollOut]:
    polls = await db.scalars(
        select(Poll).where(Poll.room_id == member.room.id).order_by(Poll.created_at.desc())
    )
    return [to_out(view, member) for view in await _views(db, polls)]


async def get_poll(db: AsyncSession, room: Room, poll_id: uuid.UUID, *, lock: bool = False) -> Poll | None:
    query = select(Poll).where(Poll.id == poll_id, Poll.room_id == room.id)
    if lock:
        # populate_existing: re-read the row now that it's locked, never a stale copy.
        query = query.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(query)


async def _view_for(db: AsyncSession, poll: Poll, member: Member) -> PollOut:
    return to_out((await _views(db, [poll]))[0], member)


async def create_poll(db: AsyncSession, member: Member, data: PollCreate, max_polls: int) -> PollOut:
    if not member.is_owner:
        raise NotAllowed
    room = member.room
    poll_id = data.id or uuid.uuid4()

    existing = await db.get(Poll, poll_id)
    if existing is not None:
        return await _replay(db, existing, member)

    count = await db.scalar(select(func.count()).select_from(Poll).where(Poll.room_id == room.id))
    if (count or 0) >= max_polls:
        raise TooManyPolls

    poll = Poll(
        id=poll_id,
        room_id=room.id,
        author_id=member.id,
        sender=data.sender,
        question=data.question,
        multiple=data.multiple,
        created_at=utcnow(),
        options=[PollOption(id=uuid.uuid4(), position=n, text=text) for n, text in enumerate(data.options)],
    )
    db.add(poll)
    announce(db, room.id, "poll.created", poll.id)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        # Either the same create arrived twice at once and the other one won,
        # or the room was deleted meanwhile.
        existing = await db.get(Poll, poll_id)
        if existing is not None:
            return await _replay(db, existing, member)
        raise RoomGone from e
    return to_out(PollView(poll), member)


async def _replay(db: AsyncSession, existing: Poll, member: Member) -> PollOut:
    if existing.room_id != member.room.id or existing.author_id != member.id:
        raise PollIdTaken
    return await _view_for(db, existing, member)


async def vote(db: AsyncSession, member: Member, poll_id: uuid.UUID, option_ids: list[uuid.UUID]) -> PollOut | None:
    """Replace the member's answer. Returns None if the poll doesn't exist (any more)."""
    poll = await get_poll(db, member.room, poll_id, lock=True)  # held until commit
    if poll is None:
        return None
    if poll.closed_at is not None:
        raise PollClosed
    picked = set(option_ids)  # the same option twice counts once
    valid = {o.id for o in poll.options}
    if not picked <= valid:
        raise BadVote("That option isn't part of this poll.")
    if len(picked) > 1 and not poll.multiple:
        raise BadVote("This poll takes one answer.")

    current = set(
        await db.scalars(
            select(PollVote.option_id).where(PollVote.poll_id == poll.id, PollVote.member_id == member.id)
        )
    )
    if picked != current:
        await db.execute(delete(PollVote).where(PollVote.poll_id == poll.id, PollVote.member_id == member.id))
        if picked:
            now = utcnow()
            await db.execute(
                insert(PollVote),
                [
                    {"poll_id": poll.id, "option_id": o, "member_id": member.id, "created_at": now}
                    for o in picked
                ],
            )
        announce(db, member.room.id, "poll.updated", poll.id)
    await db.commit()
    return await _view_for(db, poll, member)


async def close_poll(db: AsyncSession, member: Member, poll_id: uuid.UUID) -> PollOut | None:
    if not member.is_owner:
        raise NotAllowed
    poll = await get_poll(db, member.room, poll_id, lock=True)  # waits for votes being saved
    if poll is None:
        return None
    if poll.closed_at is None:
        poll.closed_at = utcnow()
        announce(db, member.room.id, "poll.updated", poll.id)
    await db.commit()
    return await _view_for(db, poll, member)


async def delete_poll(db: AsyncSession, member: Member, poll_id: uuid.UUID) -> bool:
    """Returns False if there was no such poll."""
    if not member.is_owner:
        raise NotAllowed
    poll = await get_poll(db, member.room, poll_id)
    if poll is None:
        return False
    await db.delete(poll)
    announce(db, member.room.id, "poll.deleted", poll.id)
    await db.commit()
    return True

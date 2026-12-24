import uuid

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import ROOM_GONE, DbSession, RoomMember, items_limiter, limit, votes_limiter
from app.core.config import get_settings
from app.schemas.poll import PollCreate, PollOut, PollVoteIn
from app.services import polls as poll_service
from app.services.items import RoomGone

router = APIRouter(prefix="/rooms/{code}/polls", tags=["polls"])

POLL_GONE = "This poll doesn't exist any more."
ADMIN_ONLY = "Only the room's admin can do that."


def _forbidden() -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, ADMIN_ONLY)


def _gone() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, POLL_GONE)


@router.get("", response_model=list[PollOut])
async def list_polls(member: RoomMember, db: DbSession) -> list[PollOut]:
    """Every poll in the room, newest first. Vote counts only where you may see them."""
    return await poll_service.list_polls(db, member)


@router.post("", response_model=PollOut, status_code=status.HTTP_201_CREATED, dependencies=[limit(items_limiter)])
async def create_poll(member: RoomMember, data: PollCreate, db: DbSession) -> PollOut:
    """Only the room's creator. Send your own `id` to make retries safe: the same
    id again returns the poll it already made."""
    try:
        return await poll_service.create_poll(db, member, data, get_settings().max_room_polls)
    except poll_service.NotAllowed:
        raise _forbidden()
    except poll_service.TooManyPolls:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This room has reached its poll limit. Delete an old poll first."
        )
    except poll_service.PollIdTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "That poll id is already in use.")
    except RoomGone:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ROOM_GONE)


@router.put("/{poll_id}/vote", response_model=PollOut, dependencies=[limit(votes_limiter)])
async def vote(member: RoomMember, poll_id: uuid.UUID, data: PollVoteIn, db: DbSession) -> PollOut:
    """Your whole answer: it replaces any earlier one, so repeating it is harmless.
    An empty list takes your vote back."""
    try:
        poll = await poll_service.vote(db, member, poll_id, data.option_ids)
    except poll_service.PollClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, "This poll is closed.")
    except poll_service.BadVote as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, e.message)
    if poll is None:
        raise _gone()
    return poll


@router.post("/{poll_id}/close", response_model=PollOut)
async def close_poll(member: RoomMember, poll_id: uuid.UUID, db: DbSession) -> PollOut:
    """Only the room's creator. Ends voting and shows the results to everyone."""
    try:
        poll = await poll_service.close_poll(db, member, poll_id)
    except poll_service.NotAllowed:
        raise _forbidden()
    if poll is None:
        raise _gone()
    return poll


@router.delete("/{poll_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_poll(member: RoomMember, poll_id: uuid.UUID, db: DbSession) -> Response:
    """Only the room's creator. Removes the poll and its votes for everyone."""
    try:
        deleted = await poll_service.delete_poll(db, member, poll_id)
    except poll_service.NotAllowed:
        raise _forbidden()
    if not deleted:
        raise _gone()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

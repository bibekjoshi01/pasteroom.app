"""Shared request dependencies."""

from typing import Annotated

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter, client_ip
from app.core.security import read_room_token
from app.db.session import get_db
from app.models.room import Room
from app.schemas.room import normalize_code
from app.services.rooms import get_live_room
from app.storage import LocalStorage, get_storage

DbSession = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[LocalStorage, Depends(get_storage)]

_settings = get_settings()
create_room_limiter = RateLimiter(_settings.rate_limit_create_room_per_hour, 3600)
join_limiter = RateLimiter(_settings.rate_limit_join_per_5_minutes, 300)
items_limiter = RateLimiter(_settings.rate_limit_items_per_minute, 60)
lookup_limiter = RateLimiter(_settings.rate_limit_lookup_per_minute, 60)
ALL_LIMITERS = (create_room_limiter, join_limiter, items_limiter, lookup_limiter)

ROOM_GONE = "This room doesn't exist or has expired."


def limit(limiter: RateLimiter):
    async def dependency(request: Request) -> None:
        if _settings.rate_limit_enabled:
            limiter.check(client_ip(request))

    return Depends(dependency)


async def room_by_code(code: str, db: DbSession) -> Room:
    room = await get_live_room(db, str(normalize_code(code)))
    if room is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ROOM_GONE)
    return room


@dataclass(frozen=True)
class Member:
    """The room in the URL and who is asking, as proven by their token."""

    room: Room
    id: str
    is_owner: bool


async def room_member(
    room: Annotated[Room, Depends(room_by_code)],
    authorization: Annotated[str | None, Header()] = None,
) -> Member:
    """Requires a valid token for the room in the URL."""
    token = (authorization or "").removeprefix("Bearer ").strip()
    granted = read_room_token(token) if token else None
    if granted is None or granted.room_id != room.id:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Join this room first.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Member(room=room, id=granted.member_id, is_owner=granted.is_owner)


RoomFromCode = Annotated[Room, Depends(room_by_code)]
RoomMember = Annotated[Member, Depends(room_member)]

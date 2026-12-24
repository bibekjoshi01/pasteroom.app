"""Shared request dependencies."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter, client_ip, make_limiter
from app.db.session import get_db
from app.models.room import Room
from app.schemas.room import normalize_code
from app.core.time import utcnow
from app.services.rooms import get_live_room, get_member
from app.storage import LocalStorage, get_storage

DbSession = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[LocalStorage, Depends(get_storage)]

_settings = get_settings()
create_room_limiter = make_limiter("create", _settings.rate_limit_create_room_per_hour, 3600)
join_limiter = make_limiter("join", _settings.rate_limit_join_per_5_minutes, 300)
items_limiter = make_limiter("items", _settings.rate_limit_items_per_minute, 60)
lookup_limiter = make_limiter("lookup", _settings.rate_limit_lookup_per_minute, 60)
# Opening event streams: normal clients connect once and reconnect now and then.
stream_limiter = make_limiter("stream", _settings.rate_limit_stream_per_minute, 60)
health_limiter = make_limiter("health", _settings.rate_limit_health_per_minute, 60)
votes_limiter = make_limiter("votes", _settings.rate_limit_votes_per_minute, 60)
ALL_LIMITERS = (
    create_room_limiter,
    join_limiter,
    items_limiter,
    lookup_limiter,
    stream_limiter,
    health_limiter,
    votes_limiter,
)

# Docker's own health check calls the API from inside its container. Visitors
# can't appear as loopback: nginx replaces any X-Forwarded-For they send.
_LOOPBACK = frozenset({"127.0.0.1", "::1"})

ROOM_GONE = "This room doesn't exist or has expired."


def limit(limiter: RateLimiter):
    async def dependency(request: Request) -> None:
        if _settings.rate_limit_enabled:
            await limiter.check(client_ip(request))

    return Depends(dependency)


def limit_health():
    """The health checks' limit, without counting the container's own check."""

    async def dependency(request: Request) -> None:
        ip = client_ip(request)
        if _settings.rate_limit_enabled and ip not in _LOOPBACK:
            await health_limiter.check(ip)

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


# Writing last_seen_at on every 3-second poll would turn reads into constant writes.
LAST_SEEN_RESOLUTION = timedelta(minutes=1)


async def room_member(
    room: Annotated[Room, Depends(room_by_code)],
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> Member:
    """Requires an active (not revoked) member token for the room in the URL."""
    token = (authorization or "").removeprefix("Bearer ").strip()
    # Tokens are 43 characters; refuse oversized input before hashing it.
    member = await get_member(db, room, token) if token and len(token) <= 128 else None
    if member is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Join this room first.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    now = utcnow()
    if now - member.last_seen_at >= LAST_SEEN_RESOLUTION:
        member.last_seen_at = now
        await db.commit()
    return Member(room=room, id=member.id, is_owner=member.is_owner)


RoomFromCode = Annotated[Room, Depends(room_by_code)]
RoomMember = Annotated[Member, Depends(room_member)]

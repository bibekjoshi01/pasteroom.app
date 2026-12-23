import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter

from app.api.deps import (
    DbSession,
    RoomFromCode,
    Storage,
    create_room_limiter,
    join_limiter,
    limit,
    lookup_limiter,
    RoomMember,
    stream_limiter,
)
from app.core.config import get_settings
from app.core.rate_limit import client_ip
from app.core.time import utcnow
from app.realtime import TERMINAL, StreamsUnavailable, Subscriber, TooManyStreams, get_hub
from app.schemas.item import ItemOut
from app.schemas.room import RoomCreate, RoomJoin, RoomPublic, RoomSession
from app.services import items as item_service
from app.services import rooms as room_service

router = APIRouter(prefix="/rooms", tags=["rooms"])


@router.post(
    "",
    response_model=RoomSession,
    status_code=status.HTTP_201_CREATED,
    dependencies=[limit(create_room_limiter)],
)
async def create_room(data: RoomCreate, db: DbSession, storage: Storage) -> RoomSession:
    """Create a room. Leave out `code` to get a generated one, `password` for a public room."""
    try:
        return await room_service.create_room(db, storage, data)
    except room_service.CodeTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "That code is already taken. Try another one.")


@router.get("/{code}", response_model=RoomPublic, dependencies=[limit(lookup_limiter)])
async def get_room(room: RoomFromCode) -> RoomPublic:
    """Public details, so a client knows whether to ask for a password before joining."""
    return RoomPublic.model_validate(room)


@router.post("/{code}/join", response_model=RoomSession, dependencies=[limit(join_limiter)])
async def join_room(room: RoomFromCode, data: RoomJoin, db: DbSession) -> RoomSession:
    """Exchange the password (if the room has one) for an access token."""
    try:
        return await room_service.join_room(db, room, data.password)
    except room_service.WrongPassword:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong password.")


@router.post("/{code}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_room(member: RoomMember, db: DbSession) -> None:
    """Revoke the caller's token. Their items stay; they can rejoin as a new member."""
    await room_service.revoke_member(db, member.id)


_items_json = TypeAdapter(list[ItemOut])


def _sse(event: str, data: str) -> bytes:
    """One Server-Sent Event. `data` is single-line JSON, so one data: line is enough."""
    return f"event: {event}\ndata: {data}\n\n".encode()


async def _event_stream(sub: Subscriber, snapshot: bytes, seconds_left: float) -> AsyncIterator[bytes]:
    hub = get_hub()
    settings = get_settings()
    loop = asyncio.get_running_loop()
    room_ends = loop.time() + seconds_left
    stream_ends = min(room_ends, loop.time() + settings.realtime_stream_max_seconds)
    try:
        yield _sse("snapshot", snapshot.decode())
        while True:
            remaining = stream_ends - loop.time()
            if remaining <= 0:
                if loop.time() >= room_ends:
                    yield _sse("room.gone", "{}")
                # Otherwise just end: the client reconnects straight away.
                return
            try:
                message = await asyncio.wait_for(sub.queue.get(), min(settings.realtime_heartbeat_seconds, remaining))
            except TimeoutError:
                # A comment line: keeps proxies from closing an idle connection,
                # and lets us notice a vanished client.
                yield b": ping\n\n"
                continue
            if message is None:
                return  # closed by the server (slow client, lost listener, shutdown)
            event, data = message
            yield _sse(event, data)
            if event in TERMINAL:
                return
    finally:
        hub.unsubscribe(sub)


@router.get("/{code}/events", dependencies=[limit(stream_limiter)], response_class=StreamingResponse)
async def room_events(member: RoomMember, db: DbSession, request: Request) -> StreamingResponse:
    """Live updates for the room, as Server-Sent Events.

    First event: `snapshot` (every item, newest first). Then `item.created`
    (an item), `item.deleted` ({"id"}), and finally `member.revoked` or
    `room.gone`, after which the stream ends. `: ping` comments keep it alive.
    Reconnect whenever it ends; each connection starts with a fresh snapshot.
    """
    try:
        hub = get_hub()
        # Subscribe before reading the snapshot: anything that changes in between
        # arrives as an event too (the client applies events by id, so repeats are harmless).
        sub = hub.subscribe(member.room.id, member.id, member.is_owner, client_ip(request))
    except StreamsUnavailable:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Live updates are busy. Retrying…", headers={"Retry-After": "5"}
        )
    except TooManyStreams:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many open connections.", headers={"Retry-After": "30"})
    try:
        snapshot = _items_json.dump_json(await item_service.list_items(db, member))
    except BaseException:
        hub.unsubscribe(sub)
        raise
    # The stream may stay open for minutes: give the pooled connection back now.
    await db.close()
    seconds_left = (member.room.expires_at - utcnow()).total_seconds()
    return StreamingResponse(
        _event_stream(sub, snapshot, seconds_left),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",  # nginx: send each event as soon as it's written
        },
    )

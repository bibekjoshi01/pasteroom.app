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
from app.realtime import TERMINAL, StreamsUnavailable, Subscriber, TooManyStreams, get_hub, room_settings_json
from app.schemas.item import ItemOut
from app.schemas.poll import PollOut
from app.schemas.room import RoomCreate, RoomJoin, RoomPublic, RoomSession, RoomSettings, RoomSettingsUpdate
from app.services import items as item_service
from app.services import polls as poll_service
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


@router.get("/{code}/settings", response_model=RoomSettings)
async def room_settings(member: RoomMember) -> RoomSettings:
    """The room's settings, and whether you are its creator (admin)."""
    return RoomSettings(owner_only=member.room.owner_only, is_owner=member.is_owner)


@router.patch("/{code}/settings", response_model=RoomSettings)
async def update_settings(member: RoomMember, data: RoomSettingsUpdate, db: DbSession) -> RoomSettings:
    """Only the room's creator. With `owner_only` on, other members can't share
    (they can still view, copy, download and vote)."""
    if not member.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the room's admin can change its settings.")
    owner_only = await room_service.set_owner_only(db, member.room, data.owner_only)
    return RoomSettings(owner_only=owner_only, is_owner=True)


_items_json = TypeAdapter(list[ItemOut])
_polls_json = TypeAdapter(list[PollOut])


def _sse(event: str, data: str) -> bytes:
    """One Server-Sent Event. `data` is single-line JSON, so one data: line is enough."""
    return f"event: {event}\ndata: {data}\n\n".encode()


async def _event_stream(sub: Subscriber, opening: list[bytes], seconds_left: float) -> AsyncIterator[bytes]:
    hub = get_hub()
    settings = get_settings()
    loop = asyncio.get_running_loop()
    room_ends = loop.time() + seconds_left
    stream_ends = min(room_ends, loop.time() + settings.realtime_stream_max_seconds)
    try:
        for block in opening:
            yield block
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

    It opens with the room's state: `room.updated` (its settings, and whether
    you're its admin), `polls` (every poll, newest first), then `snapshot`
    (every item, newest first). After that, changes: `item.created` (an item),
    `item.deleted` ({"id"}), `poll.updated` (a new or changed poll),
    `poll.deleted` ({"id"}), `room.updated`, and finally `member.revoked` or
    `room.gone`, after which the stream ends. `: ping` comments keep it alive.
    Reconnect whenever it ends; each connection starts with a fresh state.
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
        # Settings read fresh: the one on member.room was loaded before we subscribed.
        await db.refresh(member.room, ["owner_only"])
        opening = [
            _sse("room.updated", room_settings_json(member.room.owner_only, member.is_owner)),
            _sse("polls", _polls_json.dump_json(await poll_service.list_polls(db, member)).decode()),
            # Last: clients count the stream as up once the snapshot arrives.
            _sse("snapshot", _items_json.dump_json(await item_service.list_items(db, member)).decode()),
        ]
    except BaseException:
        hub.unsubscribe(sub)
        raise
    # The stream may stay open for minutes: give the pooled connection back now.
    await db.close()
    seconds_left = (member.room.expires_at - utcnow()).total_seconds()
    return StreamingResponse(
        _event_stream(sub, opening, seconds_left),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",  # nginx: send each event as soon as it's written
        },
    )

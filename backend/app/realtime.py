
"""Real-time room updates: Server-Sent Events, fanned out through a message bus.

How an update travels:

    POST /items ──► INSERT item ──commit──► announce ──► bus ──► every API process
                                                                     │
    browser ◄── SSE "item.created" ◄── RoomEvents (this process) ◄───┘

The bus:
- Production: Redis pub/sub. Every process, on every server, receives every
  event, so it doesn't matter which process a browser is connected to.
- Development: in-process (no Redis needed; one process is all there is).

Rules that keep it correct and cheap:
- Services `announce()` events on their database session; they are sent only
  after the transaction commits, and dropped if it rolls back.
- Payloads are tiny ids. For a new or updated item, each process loads it once
  and renders it per subscriber (`mine`, `can_delete`, and `can_edit` depend
  on who's asking).
- Events are published and handled in order by one task each, so "created"
  can't overtake a following "deleted".
- Open streams hold no database connection.
- A subscriber that can't keep up is disconnected rather than buffered without
  limit; the browser reconnects and gets a fresh snapshot.
- If the bus connection drops, every stream is closed (clients reconnect and
  resync) and the connection is re-established with backoff.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session

from app.core.redis import KEY_PREFIX
from app.models.item import Item
from app.models.room import Room

log = logging.getLogger("app.realtime")

CHANNEL = f"{KEY_PREFIX}events"

EventName = Literal[
    "item.created",
    "item.updated",
    "item.deleted",
    "poll.created",
    "poll.updated",
    "poll.deleted",
    "room.updated",
    "member.revoked",
    "room.gone",
]
# Events after which the stream ends: access is gone.
TERMINAL: frozenset[str] = frozenset({"member.revoked", "room.gone"})

QUEUE_SIZE = 256  # events waiting for one slow subscriber before they're dropped
_PENDING = "pasteroom_pending_events"


class StreamsUnavailable(Exception):
    """Too many open streams, or the bus is down. Retry shortly."""


class TooManyStreams(Exception):
    """This client (IP) or member already has the maximum number of streams open."""


# ---- announcing (called by services) -------------------------------------


def announce(db: AsyncSession, room_id: uuid.UUID, event_: EventName, ref: str | uuid.UUID | None = None) -> None:
    """Send an event once the caller's transaction commits (never if it rolls back)."""
    payload = json.dumps({"r": str(room_id), "e": event_, "i": str(ref) if ref is not None else None})
    db.sync_session.info.setdefault(_PENDING, []).append(payload)


@event.listens_for(Session, "after_commit")
def _send_after_commit(session: Session) -> None:
    pending = session.info.pop(_PENDING, None)
    if pending and _hub is not None:
        for payload in pending:
            _hub.bus.send(payload)


@event.listens_for(Session, "after_rollback")
def _drop_after_rollback(session: Session) -> None:
    session.info.pop(_PENDING, None)


def room_settings_json(owner_only: bool, is_owner: bool) -> str:
    return json.dumps({"owner_only": owner_only, "is_owner": is_owner})


# ---- the bus ---------------------------------------------------------------


class Bus(Protocol):
    """Carries event payloads to every API process (including this one)."""

    @property
    def connected(self) -> bool: ...
    def send(self, payload: str) -> None: ...
    async def start(self, deliver: Callable[[str], None], lost: Callable[[], None]) -> None: ...
    async def stop(self) -> None: ...


class MemoryBus:
    """Development: delivers straight to this process. No Redis needed."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._deliver: Callable[[str], None] | None = None

    @property
    def connected(self) -> bool:
        return self._deliver is not None

    async def start(self, deliver: Callable[[str], None], lost: Callable[[], None]) -> None:
        self._loop = asyncio.get_running_loop()
        self._deliver = deliver

    def send(self, payload: str) -> None:
        # Thread-safe: a commit can happen on another thread's event loop.
        if self._loop is not None and self._deliver is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._deliver, payload)

    async def stop(self) -> None:
        self._deliver = None


class RedisBus:
    """Production: Redis pub/sub, so every process on every server gets every event."""

    def __init__(self, redis: Callable[[], Redis]) -> None:
        self._redis = redis
        self._loop: asyncio.AbstractEventLoop | None = None
        self._outbox: asyncio.Queue[str] = asyncio.Queue()
        self._tasks: list[asyncio.Task[None]] = []
        self._connected = False
        self._ready = asyncio.Event()

    @property
    def connected(self) -> bool:
        return self._connected

    async def start(self, deliver: Callable[[str], None], lost: Callable[[], None], wait: float = 5) -> None:
        self._loop = asyncio.get_running_loop()
        self._tasks = [
            asyncio.create_task(self._listen_forever(deliver, lost), name="realtime-listen"),
            asyncio.create_task(self._publish_forever(), name="realtime-publish"),
        ]
        # Don't report ready before we can receive events (it keeps retrying after).
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._ready.wait(), wait)

    def send(self, payload: str) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._outbox.put_nowait, payload)

    async def _publish_forever(self) -> None:
        # One task, so events leave in the order they were committed.
        while True:
            payload = await self._outbox.get()
            for attempt in range(3):
                try:
                    await self._redis().publish(CHANNEL, payload)
                    break
                except RedisError:
                    if attempt == 2:
                        # Subscribers resync when their streams reconnect.
                        log.warning("Realtime: couldn't publish an event; dropping it", exc_info=True)
                    else:
                        await asyncio.sleep(0.2 * (attempt + 1))

    async def _listen_forever(self, deliver: Callable[[str], None], lost: Callable[[], None]) -> None:
        delay = 0.5
        while True:
            pubsub = self._redis().pubsub(ignore_subscribe_messages=True)
            try:
                await pubsub.subscribe(CHANNEL)
                self._connected = True
                self._ready.set()
                delay = 0.5
                log.info("Realtime: subscribed to room events")
                while True:
                    message = await pubsub.get_message(timeout=30)
                    if message is not None and message["type"] == "message":
                        deliver(message["data"])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("Realtime: lost the Redis subscription; retrying in %.1fs", delay, exc_info=True)
            finally:
                was_connected, self._connected = self._connected, False
                if was_connected:
                    lost()  # events may have been missed: everyone resyncs
                with contextlib.suppress(Exception):
                    await pubsub.aclose()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 15)

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._connected = False


# ---- subscribers and the hub -----------------------------------------------


@dataclass(eq=False)
class Subscriber:
    """One open stream: a member of a room, from one client address."""

    room_id: uuid.UUID
    id: str  # member id (named like Member.id so items render the same way)
    is_owner: bool
    client: str
    queue: asyncio.Queue[tuple[str, str] | None] = field(default_factory=lambda: asyncio.Queue(QUEUE_SIZE))
    closed: bool = False

    def send(self, event_: str, data: str) -> None:
        if self.closed:
            return
        try:
            self.queue.put_nowait((event_, data))
        except asyncio.QueueFull:
            log.info("Dropping a slow stream for room %s", self.room_id)
            self.close()

    def close(self) -> None:
        """End the stream. Pending events are dropped: the client resyncs on reconnect."""
        if self.closed:
            return
        self.closed = True
        while not self.queue.empty():
            self.queue.get_nowait()
        self.queue.put_nowait(None)


class RoomEvents:
    """The per-process hub: events in from the bus, out to this process's SSE streams."""

    def __init__(
        self,
        bus: Bus,
        sessions: async_sessionmaker[AsyncSession],
        *,
        max_streams: int,
        max_streams_per_client: int,
        max_streams_per_member: int,
    ) -> None:
        self.bus = bus
        self._sessions = sessions
        self._max_streams = max_streams
        self._max_per_client = max_streams_per_client
        self._max_per_member = max_streams_per_member
        self._rooms: dict[uuid.UUID, set[Subscriber]] = defaultdict(set)
        self._per_client: dict[str, int] = defaultdict(int)
        self._per_member: dict[str, int] = defaultdict(int)
        self._count = 0
        self._incoming: asyncio.Queue[str] = asyncio.Queue()
        self._dispatcher: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._dispatcher = asyncio.create_task(self._dispatch_forever(), name="realtime-dispatch")
        await self.bus.start(self._incoming.put_nowait, self._close_all)

    async def stop(self) -> None:
        await self.bus.stop()
        if self._dispatcher is not None:
            self._dispatcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._dispatcher
        self._close_all()

    @property
    def listening(self) -> bool:
        return self.bus.connected

    # ---- subscribers -----------------------------------------------------

    def subscribe(self, room_id: uuid.UUID, member_id: str, is_owner: bool, client: str) -> Subscriber:
        if not self.listening or self._count >= self._max_streams:
            raise StreamsUnavailable
        if self._per_client[client] >= self._max_per_client or self._per_member[member_id] >= self._max_per_member:
            raise TooManyStreams
        sub = Subscriber(room_id=room_id, id=member_id, is_owner=is_owner, client=client)
        self._rooms[room_id].add(sub)
        self._per_client[client] += 1
        self._per_member[member_id] += 1
        self._count += 1
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        subs = self._rooms.get(sub.room_id)
        if subs is None or sub not in subs:
            return
        subs.discard(sub)
        if not subs:
            del self._rooms[sub.room_id]
        for counts, key in ((self._per_client, sub.client), (self._per_member, sub.id)):
            counts[key] -= 1
            if counts[key] <= 0:
                del counts[key]
        self._count -= 1

    @property
    def stream_count(self) -> int:
        return self._count

    def _close_all(self) -> None:
        for subs in list(self._rooms.values()):
            for sub in list(subs):
                sub.close()

    # ---- dispatch --------------------------------------------------------

    async def _dispatch_forever(self) -> None:
        while True:
            payload = await self._incoming.get()
            try:
                await self._dispatch(payload)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Realtime: failed to deliver %s", payload)

    async def _dispatch(self, payload: str) -> None:
        message = json.loads(payload)
        room_id, event_, ref = uuid.UUID(message["r"]), message["e"], message.get("i")
        subs = list(self._rooms.get(room_id, ()))
        if not subs:
            return  # nobody here is watching this room

        if event_ in ("item.created", "item.updated"):
            from app.services.items import to_out  # avoid an import cycle

            async with self._sessions() as db:
                item = await db.get(Item, uuid.UUID(ref))
            if item is None:
                return  # already deleted again; its "deleted" event follows
            for sub in subs:
                sub.send(event_, to_out(item, sub).model_dump_json())
        elif event_ == "item.deleted":
            data = json.dumps({"id": ref})
            for sub in subs:
                sub.send(event_, data)
        elif event_ in ("poll.created", "poll.updated"):
            from app.services.polls import load_view, to_out as poll_out

            async with self._sessions() as db:
                view = await load_view(db, uuid.UUID(ref))
            if view is None:
                return  # deleted again; its "deleted" event follows
            # One name for both: clients add the poll, or replace their copy.
            for sub in subs:
                sub.send("poll.updated", poll_out(view, sub).model_dump_json())
        elif event_ == "poll.deleted":
            data = json.dumps({"id": ref})
            for sub in subs:
                sub.send(event_, data)
        elif event_ == "room.updated":
            async with self._sessions() as db:
                owner_only = await db.scalar(select(Room.owner_only).where(Room.id == room_id))
            if owner_only is None:
                return  # the room is gone; "room.gone" follows
            for sub in subs:
                sub.send(event_, room_settings_json(owner_only, sub.is_owner))
        elif event_ == "member.revoked":
            for sub in subs:
                if sub.id == ref:
                    sub.send(event_, "{}")
        elif event_ == "room.gone":
            for sub in subs:
                sub.send(event_, "{}")


_hub: RoomEvents | None = None


def set_hub(hub: RoomEvents | None) -> None:
    global _hub
    _hub = hub


def get_hub() -> RoomEvents:
    if _hub is None:
        raise StreamsUnavailable
    return _hub

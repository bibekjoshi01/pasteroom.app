"""Deletes expired items, rooms and their files.

Expired data is already invisible (every query filters on expires_at), so this
job is about actually freeing disk space and honouring "deleted after X".

It runs inside the API process, so it is built never to slow the API down:

- Work is done in small batches, each its own short transaction, with a pause
  between them so requests always get the database and the event loop.
- Each run stops after a time budget; a backlog (say, after an outage) drains
  over several runs instead of in one huge transaction.
- Every cleanup statement has a statement and lock timeout, so it gives up
  rather than waits behind, or holds up, real requests.
- Disk work runs in worker threads, never on the event loop.

Safe to run in several server processes at once: Postgres advisory locks let
only one of them clean (and one sweep orphans) at a time; the others skip.

Failures never crash anything: they are counted in `status`, logged loudly once
they repeat, and reported by GET /health/cleanup for monitoring.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NamedTuple, TypeVar

import anyio
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.time import utcnow
from app.models.item import Item
from app.models.room import Room
from app.realtime import announce
from app.storage import LocalStorage

log = logging.getLogger(__name__)

# Any fixed numbers, shared by every process running this job. Separate locks, so
# a long orphan sweep never stops expired rooms from being deleted.
_CLEANUP_LOCK_ID = 7_301_164_825
_ORPHAN_LOCK_ID = 7_301_164_826

# A file or folder with no row in the database is left over from a crash or a
# failed delete. Only touch ones idle this long, to never race a fresh upload.
ORPHAN_MIN_AGE_SECONDS = 3600

# Rows deleted per transaction: small enough that each one takes milliseconds.
BATCH_SIZE = 500
# Ids per "IN (...)" query. Postgres allows at most 32,767 parameters per query.
ID_CHUNK = 1000
# Breather between batches, so requests queued behind cleanup run first.
BATCH_PAUSE_SECONDS = 0.05
# Applied to every cleanup statement. A request's own queries are not affected.
STATEMENT_TIMEOUT = "15s"
LOCK_TIMEOUT = "3s"

# Failures in a row before the job logs an error (one bad run is just a warning).
ALERT_AFTER_FAILURES = 3

T = TypeVar("T")


def _chunks(items: list[T], size: int = ID_CHUNK) -> Iterator[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


async def _begin_guarded(db: AsyncSession, lock_id: int) -> bool:
    """Start a transaction with cleanup's timeouts and take `lock_id` for it.
    False (and rolled back) if another process holds the lock."""
    await db.execute(text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
    await db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
    # Released automatically when this transaction ends.
    if await db.scalar(select(func.pg_try_advisory_xact_lock(lock_id))):
        return True
    await db.rollback()
    return False


class Purged(NamedTuple):
    rooms: int
    items: int
    finished: bool  # False: the time budget ran out with expired rows left


async def purge_expired(
    db: AsyncSession,
    storage: LocalStorage,
    *,
    batch_size: int = BATCH_SIZE,
    budget_seconds: float = 20.0,
) -> Purged:
    """Delete expired items and rooms, `batch_size` rows per transaction, for at
    most `budget_seconds`. Files go after their rows, so nothing points at a
    missing file; one left behind by a crash is removed by the orphan sweep."""
    deadline = time.monotonic() + budget_seconds
    rooms_total = items_total = 0
    while True:
        if not await _begin_guarded(db, _CLEANUP_LOCK_ID):
            return Purged(rooms_total, items_total, finished=True)  # another process is on it
        now = utcnow()

        # Items first, so deleting a room never cascades through thousands of rows.
        oldest_items = (
            select(Item.id).where(Item.expires_at <= now).order_by(Item.expires_at).limit(batch_size)
        )
        items = (
            await db.execute(
                delete(Item)
                .where(Item.id.in_(oldest_items.scalar_subquery()))
                .returning(Item.room_id, Item.id, Item.kind)
            )
        ).all()

        rooms: list[uuid.UUID] = []
        if len(items) < batch_size:  # expired items are done: on to rooms
            oldest_rooms = select(Room.id).where(Room.expires_at <= now).order_by(Room.expires_at).limit(batch_size)
            # Their members (and any items left) go with them: ON DELETE CASCADE.
            rooms = list(
                (await db.scalars(delete(Room).where(Room.id.in_(oldest_rooms.scalar_subquery())).returning(Room.id))).all()
            )
            for room_id in rooms:
                announce(db, room_id, "room.gone")  # closes open streams, on commit
        await db.commit()

        await _delete_files(storage, ((room_id, item_id) for room_id, item_id, kind in items if kind == "file"))
        for room_id in rooms:
            await storage.delete_room(room_id)

        rooms_total += len(rooms)
        items_total += len(items)
        if len(items) < batch_size and len(rooms) < batch_size:
            return Purged(rooms_total, items_total, finished=True)
        if time.monotonic() >= deadline:
            return Purged(rooms_total, items_total, finished=False)
        await asyncio.sleep(BATCH_PAUSE_SECONDS)


async def _delete_files(storage: LocalStorage, files: Iterable[tuple[uuid.UUID, uuid.UUID]]) -> None:
    for room_id, item_id in files:
        try:
            await storage.delete(room_id, item_id)
        except OSError:  # the orphan sweep retries it later
            log.warning("Couldn't delete file %s/%s", room_id, item_id, exc_info=True)


async def _known(db: AsyncSession, column, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """Which of `ids` exist in `column`, asked in chunks the database accepts."""
    found: set[uuid.UUID] = set()
    for chunk in _chunks(ids):
        found.update((await db.scalars(select(column).where(column.in_(chunk)))).all())
        await asyncio.sleep(0)
    return found


async def purge_orphan_folders(db: AsyncSession, storage: LocalStorage, min_age: float = ORPHAN_MIN_AGE_SECONDS) -> int:
    """Delete upload folders whose room no longer exists. Returns how many."""
    on_disk = await anyio.to_thread.run_sync(storage.room_ids_older_than, min_age)
    if not on_disk:
        return 0
    known = await _known(db, Room.id, on_disk)
    orphans = [room_id for room_id in on_disk if room_id not in known]
    for room_id in orphans:
        await storage.delete_room(room_id)
    return len(orphans)


async def purge_orphan_files(db: AsyncSession, storage: LocalStorage, min_age: float = ORPHAN_MIN_AGE_SECONDS) -> int:
    """Delete stored files whose item no longer exists (e.g. an unlink that failed
    after the item was deleted). Only files idle for `min_age`, so an upload in
    progress, whose row is written after its file, is never touched."""
    on_disk = await anyio.to_thread.run_sync(storage.files_older_than, min_age)
    if not on_disk:
        return 0
    known = await _known(db, Item.id, [item_id for _, item_id in on_disk])
    orphans = [(room_id, item_id) for room_id, item_id in on_disk if item_id not in known]
    await _delete_files(storage, orphans)
    return len(orphans)


async def sweep_orphans(db: AsyncSession, storage: LocalStorage) -> tuple[int, int] | None:
    """Both orphan sweeps, by one process at a time. None if another is sweeping."""
    if not await _begin_guarded(db, _ORPHAN_LOCK_ID):
        return None
    try:
        return await purge_orphan_folders(db, storage), await purge_orphan_files(db, storage)
    finally:
        await db.rollback()  # read-only; ends the transaction and releases the lock


# ---------- status, for monitoring ----------

State = Literal["ok", "degraded", "starting", "disabled"]


@dataclass
class CleanupStatus:
    """This process's view of the job. Read by GET /health/cleanup."""

    interval: float = 0
    started_at: datetime | None = None
    last_run_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int = 0
    backlog: bool = False  # the last run stopped at its time budget with work left
    rooms_deleted: int = 0  # since this process started
    items_deleted: int = 0

    def state(self, now: datetime | None = None) -> State:
        if self.interval <= 0:
            return "disabled"
        now = now or utcnow()
        if self.consecutive_failures >= ALERT_AFTER_FAILURES:
            return "degraded"
        # Silent for 10 intervals (10 min by default): stuck, or failing to even start.
        since = self.last_success_at or self.started_at
        if since is not None and (now - since).total_seconds() > max(10 * self.interval, 300):
            return "degraded"
        return "ok" if self.last_success_at else "starting"

    def succeeded(self, purged: Purged) -> None:
        if self.consecutive_failures >= ALERT_AFTER_FAILURES:
            log.warning("Cleanup recovered after %d failed runs", self.consecutive_failures)
        self.last_run_at = self.last_success_at = utcnow()
        self.consecutive_failures = 0
        self.last_error = None
        self.backlog = not purged.finished
        self.rooms_deleted += purged.rooms
        self.items_deleted += purged.items

    def failed(self, error: BaseException) -> None:
        self.last_run_at = utcnow()
        self.consecutive_failures += 1
        # Only the type: the message can hold SQL or paths, and /health/cleanup is public.
        # The full error is in the log.
        self.last_error = type(error).__name__
        if self.consecutive_failures == ALERT_AFTER_FAILURES or self.consecutive_failures % 60 == 0:
            log.error(
                "Cleanup has failed %d times in a row; expired rooms are not being deleted. Last error: %s: %s",
                self.consecutive_failures,
                self.last_error,
                error,
            )


status = CleanupStatus()


async def run_cleanup_forever(
    sessions: async_sessionmaker[AsyncSession],
    storage: LocalStorage,
    interval: float,
    *,
    batch_size: int = BATCH_SIZE,
    budget_seconds: float = 20.0,
    orphan_interval: float = 1800.0,
) -> None:
    status.interval = interval
    status.started_at = utcnow()
    next_orphan_sweep = time.monotonic() + 60  # not during startup
    while True:
        try:
            async with sessions() as db:
                purged = await purge_expired(db, storage, batch_size=batch_size, budget_seconds=budget_seconds)
                if purged.rooms or purged.items:
                    log.info("Cleanup removed %d rooms and %d items", purged.rooms, purged.items)
                if not purged.finished:
                    log.warning("Cleanup has a backlog; continuing shortly")
                if time.monotonic() >= next_orphan_sweep:
                    swept = await sweep_orphans(db, storage)
                    next_orphan_sweep = time.monotonic() + orphan_interval
                    if swept and any(swept):
                        log.warning("Cleanup removed %d orphaned folders and %d orphaned files", *swept)
            status.succeeded(purged)
        except Exception as error:  # keep the loop alive; one bad run mustn't stop future ones
            log.warning("Cleanup run failed", exc_info=True)
            status.failed(error)
        # A backlog drains in steady slices; otherwise wait the full interval.
        await asyncio.sleep(min(interval, 5) if status.backlog else interval)

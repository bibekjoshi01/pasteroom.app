"""Deletes expired items, rooms and their files.

Expired data is already invisible (every query filters on expires_at), so this
job is about actually freeing disk space and honouring "deleted after X".

Safe to run in several server processes at once: a Postgres advisory lock lets
only one of them clean at a time; the others skip that round.
"""

import asyncio
import logging

import anyio
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.time import utcnow
from app.models.item import Item
from app.models.room import Room
from app.realtime import announce
from app.storage import LocalStorage

log = logging.getLogger(__name__)

# Any fixed number, shared by every process running this job.
_CLEANUP_LOCK_ID = 7_301_164_825
# A room folder with no room in the database is left over from a crash or a
# failed request. Only touch ones idle this long, to never race a fresh upload.
ORPHAN_MIN_AGE_SECONDS = 3600


async def purge_expired(db: AsyncSession, storage: LocalStorage) -> tuple[int, int]:
    """Returns (rooms deleted, items deleted). (0, 0) if another process is cleaning."""
    # Released automatically when this transaction ends.
    if not await db.scalar(select(func.pg_try_advisory_xact_lock(_CLEANUP_LOCK_ID))):
        await db.rollback()
        return 0, 0
    now = utcnow()

    expired_files = (
        await db.execute(select(Item.room_id, Item.id).where(Item.kind == "file", Item.expires_at <= now))
    ).all()
    items_deleted = (await db.execute(delete(Item).where(Item.expires_at <= now))).rowcount

    expired_rooms = (await db.scalars(select(Room.id).where(Room.expires_at <= now))).all()
    # Items inside these rooms go with them (ON DELETE CASCADE).
    await db.execute(delete(Room).where(Room.expires_at <= now))
    for room_id in expired_rooms:
        announce(db, room_id, "room.gone")  # closes open streams, on commit
    await db.commit()

    # Delete files only after the rows are gone, so nothing points at a missing file.
    for room_id, item_id in expired_files:
        await storage.delete(room_id, item_id)
    for room_id in expired_rooms:
        await storage.delete_room(room_id)

    return len(expired_rooms), items_deleted or 0


async def purge_orphan_folders(db: AsyncSession, storage: LocalStorage, min_age: float = ORPHAN_MIN_AGE_SECONDS) -> int:
    """Delete upload folders whose room no longer exists. Returns how many."""
    on_disk = await anyio.to_thread.run_sync(storage.room_ids_older_than, min_age)
    if not on_disk:
        return 0
    known = set((await db.scalars(select(Room.id).where(Room.id.in_(on_disk)))).all())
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
    known = set((await db.scalars(select(Item.id).where(Item.id.in_([i for _, i in on_disk])))).all())
    orphans = [(room_id, item_id) for room_id, item_id in on_disk if item_id not in known]
    for room_id, item_id in orphans:
        await storage.delete(room_id, item_id)
    return len(orphans)


async def run_cleanup_forever(
    sessions: async_sessionmaker[AsyncSession], storage: LocalStorage, interval: float
) -> None:
    while True:
        try:
            async with sessions() as db:
                rooms, items = await purge_expired(db, storage)
                orphans = await purge_orphan_folders(db, storage)
                orphan_files = await purge_orphan_files(db, storage)
            if rooms or items:
                log.info("Cleanup removed %d rooms and %d items", rooms, items)
            if orphans:
                log.warning("Cleanup removed %d orphaned upload folders", orphans)
            if orphan_files:
                log.warning("Cleanup removed %d orphaned files", orphan_files)
        except Exception:  # keep the loop alive; one bad run mustn't stop future ones
            log.exception("Cleanup run failed")
        await asyncio.sleep(interval)

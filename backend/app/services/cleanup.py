"""Deletes expired items, rooms and their files.

Expired data is already invisible (every query filters on expires_at), so this
job is about actually freeing disk space and honouring "deleted after X".
"""

import asyncio
import logging

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.time import utcnow
from app.models.item import Item
from app.models.room import Room
from app.storage import LocalStorage

log = logging.getLogger(__name__)


async def purge_expired(db: AsyncSession, storage: LocalStorage) -> tuple[int, int]:
    """Returns (rooms deleted, items deleted)."""
    now = utcnow()

    expired_files = (
        await db.execute(select(Item.room_id, Item.id).where(Item.kind == "file", Item.expires_at <= now))
    ).all()
    items_deleted = (await db.execute(delete(Item).where(Item.expires_at <= now))).rowcount

    expired_rooms = (await db.scalars(select(Room.id).where(Room.expires_at <= now))).all()
    # Items inside these rooms go with them (ON DELETE CASCADE).
    await db.execute(delete(Room).where(Room.expires_at <= now))
    await db.commit()

    # Delete files only after the rows are gone, so nothing points at a missing file.
    for room_id, item_id in expired_files:
        await storage.delete(room_id, item_id)
    for room_id in expired_rooms:
        await storage.delete_room(room_id)

    return len(expired_rooms), items_deleted or 0


async def run_cleanup_forever(
    sessions: async_sessionmaker[AsyncSession], storage: LocalStorage, interval: float
) -> None:
    while True:
        try:
            async with sessions() as db:
                rooms, items = await purge_expired(db, storage)
            if rooms or items:
                log.info("Cleanup removed %d rooms and %d items", rooms, items)
        except Exception:  # keep the loop alive; one bad run mustn't stop future ones
            log.exception("Cleanup run failed")
        await asyncio.sleep(interval)

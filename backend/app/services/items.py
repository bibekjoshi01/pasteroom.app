import uuid
from datetime import datetime, timedelta

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.models.item import Item
from app.models.room import Room
from app.schemas.item import FileInfo, ItemOut, TextItemCreate
from app.storage import LocalStorage


def to_out(item: Item) -> ItemOut:
    return ItemOut(
        id=item.id,
        kind=item.kind,  # type: ignore[arg-type]
        sender=item.sender,
        text=item.text,
        file=(
            FileInfo(name=item.file_name, size=item.file_size, content_type=item.content_type)
            if item.kind == "file" and item.file_name is not None and item.file_size is not None
            else None
        ),
        created_at=item.created_at,
        expires_at=item.expires_at,
    )


def item_expiry(room: Room, expires_in: int) -> datetime:
    """An item never outlives the lifetime it asked for, or its room."""
    return min(utcnow() + timedelta(seconds=expires_in), room.expires_at)


async def list_items(db: AsyncSession, room: Room) -> list[ItemOut]:
    rows = await db.scalars(
        select(Item)
        .where(Item.room_id == room.id, Item.expires_at > utcnow())
        .order_by(Item.created_at.desc())
    )
    return [to_out(item) for item in rows]


async def get_item(db: AsyncSession, room: Room, item_id: uuid.UUID) -> Item | None:
    item = await db.scalar(select(Item).where(Item.id == item_id, Item.room_id == room.id))
    if item is None or item.expires_at <= utcnow():
        return None
    return item


async def add_text(db: AsyncSession, room: Room, data: TextItemCreate) -> ItemOut:
    item = Item(
        room_id=room.id,
        kind="text",
        sender=data.sender,
        text=data.text,
        created_at=utcnow(),
        expires_at=item_expiry(room, data.expires_in),
    )
    db.add(item)
    await db.commit()
    return to_out(item)


async def add_file(
    db: AsyncSession,
    storage: LocalStorage,
    room: Room,
    upload: UploadFile,
    sender: str,
    expires_in: int,
    max_bytes: int,
) -> ItemOut:
    item_id = uuid.uuid4()
    # Write the file first; only record it once it's safely on disk.
    size = await storage.save(room.id, item_id, upload, max_bytes)
    item = Item(
        id=item_id,
        room_id=room.id,
        kind="file",
        sender=sender,
        file_name=(upload.filename or "file")[:255],
        file_size=size,
        content_type=(upload.content_type or "application/octet-stream")[:255],
        created_at=utcnow(),
        expires_at=item_expiry(room, expires_in),
    )
    db.add(item)
    try:
        await db.commit()
    except BaseException:
        await storage.delete(room.id, item_id)
        raise
    return to_out(item)


async def delete_item(db: AsyncSession, storage: LocalStorage, item: Item) -> None:
    room_id, item_id, is_file = item.room_id, item.id, item.kind == "file"
    await db.delete(item)
    await db.commit()
    if is_file:
        await storage.delete(room_id, item_id)

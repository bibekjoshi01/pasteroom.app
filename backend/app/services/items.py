import uuid
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import anyio
from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import clean_file_name
from app.core.time import utcnow
from app.models.item import Item
from app.models.room import Room
from app.schemas.item import FileInfo, ItemOut, TextItemCreate
from app.storage import FileTooLarge, LocalStorage

if TYPE_CHECKING:
    from app.api.deps import Member


class RoomGone(Exception):
    """The room was deleted (expired) while the request was in progress."""


class RoomFull(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class OutOfSpace(Exception):
    """The server's disk is nearly full."""


async def _commit_new(db: AsyncSession) -> None:
    try:
        await db.commit()
    except IntegrityError as e:
        # The only foreign key is room_id: the room vanished under us.
        await db.rollback()
        raise RoomGone from e


async def check_room_capacity(db: AsyncSession, room: Room, max_items: int) -> None:
    count = await db.scalar(
        select(func.count()).select_from(Item).where(Item.room_id == room.id, Item.expires_at > utcnow())
    )
    if (count or 0) >= max_items:
        raise RoomFull(f"This room is full ({max_items} items). Delete something or create a new room.")


async def room_bytes_used(db: AsyncSession, room: Room) -> int:
    used = await db.scalar(
        select(func.coalesce(func.sum(Item.file_size), 0)).where(
            Item.room_id == room.id, Item.kind == "file", Item.expires_at > utcnow()
        )
    )
    return int(used or 0)


def can_delete(item: Item, member: "Member") -> bool:
    """Your own items, or anything if you created the room."""
    return member.is_owner or (item.author_id is not None and item.author_id == member.id)


def to_out(item: Item, member: "Member") -> ItemOut:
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
        mine=item.author_id is not None and item.author_id == member.id,
        can_delete=can_delete(item, member),
    )


def item_expiry(room: Room, expires_in: int) -> datetime:
    """An item never outlives the lifetime it asked for, or its room."""
    return min(utcnow() + timedelta(seconds=expires_in), room.expires_at)


async def list_items(db: AsyncSession, member: "Member") -> list[ItemOut]:
    rows = await db.scalars(
        select(Item)
        .where(Item.room_id == member.room.id, Item.expires_at > utcnow())
        .order_by(Item.created_at.desc())
    )
    return [to_out(item, member) for item in rows]


async def get_item(db: AsyncSession, room: Room, item_id: uuid.UUID) -> Item | None:
    item = await db.scalar(select(Item).where(Item.id == item_id, Item.room_id == room.id))
    if item is None or item.expires_at <= utcnow():
        return None
    return item


async def add_text(db: AsyncSession, member: "Member", data: TextItemCreate, max_items: int) -> ItemOut:
    room = member.room
    await check_room_capacity(db, room, max_items)
    item = Item(
        room_id=room.id,
        kind="text",
        sender=data.sender,
        author_id=member.id,
        text=data.text,
        created_at=utcnow(),
        expires_at=item_expiry(room, data.expires_in),
    )
    db.add(item)
    await _commit_new(db)
    return to_out(item, member)


async def add_file(
    db: AsyncSession,
    storage: LocalStorage,
    member: "Member",
    upload: UploadFile,
    sender: str,
    expires_in: int,
    max_bytes: int,
    max_items: int,
    max_room_bytes: int,
    min_free_bytes: int,
) -> ItemOut:
    room = member.room
    await check_room_capacity(db, room, max_items)
    room_left = max_room_bytes - await room_bytes_used(db, room)
    if room_left <= 0:
        raise RoomFull("This room has reached its storage limit. Delete some files or create a new room.")
    free = await anyio.to_thread.run_sync(storage.free_bytes)
    if free - max_bytes < min_free_bytes:
        raise OutOfSpace
    # End the read-only transaction so its pooled DB connection is free while the
    # file (up to 100 MB) is copied into storage. Commit, not rollback: with
    # expire_on_commit=False our loaded objects stay readable afterwards.
    await db.commit()

    item_id = uuid.uuid4()
    # Write the file first; only record it once it's safely on disk.
    try:
        size = await storage.save(room.id, item_id, upload, min(max_bytes, room_left))
    except FileTooLarge:
        if room_left < max_bytes:
            raise RoomFull("This file doesn't fit in the room's remaining storage. Delete some files first.")
        raise
    item = Item(
        id=item_id,
        room_id=room.id,
        kind="file",
        sender=sender,
        author_id=member.id,
        file_name=clean_file_name(upload.filename),
        file_size=size,
        content_type=(upload.content_type or "application/octet-stream")[:255],
        created_at=utcnow(),
        expires_at=item_expiry(room, expires_in),
    )
    db.add(item)
    try:
        await _commit_new(db)
    except BaseException:
        await storage.delete(room.id, item_id)
        raise
    return to_out(item, member)


async def delete_item(db: AsyncSession, storage: LocalStorage, item: Item) -> None:
    room_id, item_id, is_file = item.room_id, item.id, item.kind == "file"
    await db.delete(item)
    await db.commit()
    if is_file:
        await storage.delete(room_id, item_id)

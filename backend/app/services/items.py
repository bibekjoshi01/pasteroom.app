import logging
import uuid
from datetime import datetime, timedelta
from typing import Protocol

import anyio
from fastapi import UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import clean_file_name
from app.core.time import utcnow
from app.models.item import Item
from app.models.room import Room
from app.realtime import announce
from app.schemas.item import FileInfo, ItemOut, TextItemCreate, TextItemUpdate
from app.storage import FileTooLarge, LocalStorage


class Viewer(Protocol):
    """Whoever an item is shown to: a request's member, or an open event stream."""

    @property
    def id(self) -> str: ...
    @property
    def is_owner(self) -> bool: ...


class Member(Viewer, Protocol):
    @property
    def room(self) -> Room: ...


log = logging.getLogger("app.items")


class RoomGone(Exception):
    """The room was deleted (expired) while the request was in progress."""


class RoomFull(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class OutOfSpace(Exception):
    """The server's disk is nearly full."""


class SharingClosed(Exception):
    """The room's creator turned on "Only Admin Can Share"."""


async def check_can_share(db: AsyncSession, member: Member) -> None:
    """Refuses members who may not share right now.

    Reads the setting with FOR SHARE: the room's row stays locked until this
    transaction ends, so the setting can't flip between this check and the
    insert (turning it on waits for shares already being saved, then applies).
    """
    owner_only = await db.scalar(
        select(Room.owner_only).where(Room.id == member.room.id).with_for_update(read=True)
    )
    if owner_only is None:
        raise RoomGone
    if owner_only and not member.is_owner:
        raise SharingClosed


async def _commit_new(db: AsyncSession, item: Item) -> None:
    """Insert the item and announce it; the event goes out only if the insert commits."""
    try:
        announce(db, item.room_id, "item.created", item.id)  # sent only if the commit succeeds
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


async def own_batch(db: AsyncSession, member: Member, batch_id: uuid.UUID | None) -> uuid.UUID | None:
    """The batch id, if it is free or already this member's own.

    Batch ids are visible to everyone in the room, so without this check another
    member could slip an item into someone else's message. Such an item is
    simply shared on its own.
    """
    if batch_id is None:
        return None
    taken = await db.scalar(
        select(Item.id)
        .where(
            Item.room_id == member.room.id,
            Item.batch_id == batch_id,
            or_(Item.author_id.is_(None), Item.author_id != member.id),
        )
        .limit(1)
    )
    return None if taken is not None else batch_id


def can_delete(item: Item, member: Viewer) -> bool:
    """Your own items, or anything if you created the room."""
    return member.is_owner or (item.author_id is not None and item.author_id == member.id)

def can_edit(item: Item, member: Viewer) -> bool:
    """Only the original author can edit their own text items."""
    return item.kind == "text" and item.author_id is not None and item.author_id == member.id

def to_out(item: Item, member: Viewer) -> ItemOut:
    return ItemOut(
        id=item.id,
        kind=item.kind,  # type: ignore[arg-type]
        sender=item.sender,
        batch_id=item.batch_id,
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
        can_edit=can_edit(item, member),
    )


def item_expiry(room: Room, expires_in: int) -> datetime:
    """An item never outlives the lifetime it asked for, or its room."""
    return min(utcnow() + timedelta(seconds=expires_in), room.expires_at)


async def list_items(db: AsyncSession, member: Member) -> list[ItemOut]:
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


async def add_text(db: AsyncSession, member: Member, data: TextItemCreate, max_items: int) -> ItemOut:
    room = member.room
    await check_can_share(db, member)
    await check_room_capacity(db, room, max_items)
    item = Item(
        id=uuid.uuid4(),
        room_id=room.id,
        kind="text",
        sender=data.sender,
        author_id=member.id,
        batch_id=await own_batch(db, member, data.batch_id),
        text=data.text,
        created_at=utcnow(),
        expires_at=item_expiry(room, data.expires_in),
    )
    db.add(item)
    await _commit_new(db, item)
    return to_out(item, member)

async def edit_text(db: AsyncSession, item: Item, text: str, member: Member) -> ItemOut:
    item.text = text
    announce(db, item.room_id, "item.updated", item.id)
    await db.commit()
    return to_out(item, member)


async def add_file(
    db: AsyncSession,
    storage: LocalStorage,
    member: Member,
    upload: UploadFile,
    sender: str,
    expires_in: int,
    max_bytes: int,
    max_items: int,
    max_room_bytes: int,
    min_free_bytes: int,
    batch_id: uuid.UUID | None = None,
) -> ItemOut:
    room = member.room
    await check_can_share(db, member)  # fail before the upload, not after
    await check_room_capacity(db, room, max_items)
    batch_id = await own_batch(db, member, batch_id)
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
    try:
        # Again, in the transaction that saves it: the setting may have changed
        # while the file was uploading.
        await check_can_share(db, member)
    except BaseException:
        await db.rollback()
        await storage.delete(room.id, item_id)
        raise
    item = Item(
        id=item_id,
        room_id=room.id,
        kind="file",
        sender=sender,
        author_id=member.id,
        batch_id=batch_id,
        file_name=clean_file_name(upload.filename),
        file_size=size,
        content_type=(upload.content_type or "application/octet-stream")[:255],
        created_at=utcnow(),
        expires_at=item_expiry(room, expires_in),
    )
    db.add(item)
    try:
        await _commit_new(db, item)
    except BaseException:
        await storage.delete(room.id, item_id)
        raise
    return to_out(item, member)


async def delete_item(db: AsyncSession, storage: LocalStorage, item: Item) -> None:
    room_id, item_id, is_file = item.room_id, item.id, item.kind == "file"
    await db.delete(item)
    announce(db, room_id, "item.deleted", item_id)
    await db.commit()
    if is_file:
        # The row is gone, so the item is gone for everyone. If the file can't be
        # removed right now, cleanup's orphan sweep removes it later.
        try:
            await storage.delete(room_id, item_id)
        except OSError:
            log.warning("Couldn't delete file %s/%s; cleanup will retry", room_id, item_id, exc_info=True)

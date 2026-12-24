"""Room business logic. Routes stay thin and call into here."""

import secrets
import uuid
from datetime import timedelta

import anyio

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limits import GENERATED_CODE_ALPHABET, GENERATED_CODE_LENGTH
from app.core.security import hash_password, hash_token, new_member_id, new_room_token, verify_password
from app.core.time import utcnow
from app.models.member import RoomMember
from app.models.room import Room
from app.realtime import announce
from app.schemas.room import RoomCreate, RoomPublic, RoomSession
from app.storage import LocalStorage


class CodeTaken(Exception):
    pass


class WrongPassword(Exception):
    pass


def generate_code() -> str:
    # `secrets` is cryptographically secure; `random` would make codes guessable.
    return "".join(secrets.choice(GENERATED_CODE_ALPHABET) for _ in range(GENERATED_CODE_LENGTH))


def add_member(db: AsyncSession, room: Room, *, is_owner: bool) -> RoomSession:
    """A fresh member identity for one device: the room's creator, or someone joining.
    Staged in the session; the caller commits. Only the token's hash is stored."""
    token = new_room_token()
    db.add(RoomMember(id=new_member_id(), room_id=room.id, token_hash=hash_token(token), is_owner=is_owner))
    return RoomSession(room=RoomPublic.model_validate(room), token=token, is_owner=is_owner)


async def get_member(db: AsyncSession, room: Room, token: str) -> RoomMember | None:
    """The active member this token belongs to, in this room."""
    return await db.scalar(
        select(RoomMember).where(
            RoomMember.token_hash == hash_token(token),
            RoomMember.room_id == room.id,
            RoomMember.revoked_at.is_(None),
        )
    )


async def revoke_member(db: AsyncSession, member_id: str) -> None:
    """Leave Room: the token stops working everywhere, at once."""
    member = await db.get(RoomMember, member_id)
    if member is not None and member.revoked_at is None:
        member.revoked_at = utcnow()
        announce(db, member.room_id, "member.revoked", member.id)  # ends its open streams
        await db.commit()


async def get_live_room(db: AsyncSession, code: str) -> Room | None:
    """A room by code, or None if it doesn't exist or has expired."""
    room = await db.scalar(select(Room).where(Room.code == code))
    if room is None or room.expires_at <= utcnow():
        return None
    return room


async def _remove_expired_with_code(db: AsyncSession, storage: LocalStorage, code: str) -> None:
    """An expired room the cleanup job hasn't reached yet must not block its code."""
    stale = await db.scalar(select(Room).where(Room.code == code, Room.expires_at <= utcnow()))
    if stale is not None:
        await db.delete(stale)
        announce(db, stale.id, "room.gone")
        await db.flush()
        await storage.delete_room(stale.id)


async def create_room(db: AsyncSession, storage: LocalStorage, data: RoomCreate) -> RoomSession:
    # scrypt is deliberately slow (~50 ms of CPU). Run it in a worker thread so
    # it doesn't freeze every other request on the event loop meanwhile.
    password_hash = (
        await anyio.to_thread.run_sync(hash_password, data.password) if data.password is not None else None
    )
    wants_code = data.code is not None
    # A chosen code gets one try; a generated one retries on the (rare) collision.
    attempts = 1 if wants_code else 5

    for _ in range(attempts):
        code = data.code if wants_code else generate_code()
        assert code is not None
        await _remove_expired_with_code(db, storage, code)
        now = utcnow()
        room = Room(
            id=uuid.uuid4(),  # known now, so the owner can be added in the same transaction
            code=code,
            name=data.name,
            password_hash=password_hash,
            created_at=now,
            expires_at=now + timedelta(seconds=data.expires_in),
        )
        db.add(room)
        session = add_member(db, room, is_owner=True)
        try:
            # Rely on the UNIQUE constraint rather than "check, then insert":
            # two requests checking at the same moment would both see the code free.
            await db.commit()
        except IntegrityError:
            await db.rollback()
            continue
        return session

    raise CodeTaken


async def join_room(db: AsyncSession, room: Room, password: str | None) -> RoomSession:
    if room.password_hash is not None and (
        password is None or not await anyio.to_thread.run_sync(verify_password, password, room.password_hash)
    ):
        raise WrongPassword
    session = add_member(db, room, is_owner=False)
    await db.commit()
    return session


async def set_owner_only(db: AsyncSession, room: Room, owner_only: bool) -> bool:
    """Turn "Only Admin Can Share" on or off. Returns the setting now in force.

    One UPDATE that matches only when the value actually changes: repeating a
    request (double click, retry) changes nothing and announces nothing.
    """
    changed = await db.scalar(
        update(Room)
        .where(Room.id == room.id, Room.owner_only.is_not(owner_only))
        .values(owner_only=owner_only)
        .returning(Room.id)
    )
    if changed is not None:
        announce(db, room.id, "room.updated")
    await db.commit()
    return owner_only

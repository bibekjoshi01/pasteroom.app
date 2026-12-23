"""Room business logic. Routes stay thin and call into here."""

import secrets
from datetime import timedelta

import anyio

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limits import GENERATED_CODE_ALPHABET, GENERATED_CODE_LENGTH
from app.core.security import create_room_token, hash_password, new_member_id, verify_password
from app.core.time import utcnow
from app.models.room import Room
from app.schemas.room import RoomCreate, RoomPublic, RoomSession
from app.storage import LocalStorage


class CodeTaken(Exception):
    pass


class WrongPassword(Exception):
    pass


def generate_code() -> str:
    # `secrets` is cryptographically secure; `random` would make codes guessable.
    return "".join(secrets.choice(GENERATED_CODE_ALPHABET) for _ in range(GENERATED_CODE_LENGTH))


def session_for(room: Room, *, is_owner: bool) -> RoomSession:
    """A fresh member identity for one device: the room's creator, or someone joining."""
    return RoomSession(
        room=RoomPublic.model_validate(room),
        token=create_room_token(room.id, room.expires_at.timestamp(), new_member_id(), is_owner),
        is_owner=is_owner,
    )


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
            code=code,
            name=data.name,
            password_hash=password_hash,
            created_at=now,
            expires_at=now + timedelta(seconds=data.expires_in),
        )
        db.add(room)
        try:
            # Rely on the UNIQUE constraint rather than "check, then insert":
            # two requests checking at the same moment would both see the code free.
            await db.commit()
        except IntegrityError:
            await db.rollback()
            continue
        return session_for(room, is_owner=True)

    raise CodeTaken


async def join_room(room: Room, password: str | None) -> RoomSession:
    if room.password_hash is not None and (
        password is None or not await anyio.to_thread.run_sync(verify_password, password, room.password_hash)
    ):
        raise WrongPassword
    return session_for(room, is_owner=False)

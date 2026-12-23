from fastapi import APIRouter, HTTPException, status

from app.api.deps import (
    DbSession,
    RoomFromCode,
    Storage,
    create_room_limiter,
    join_limiter,
    limit,
    lookup_limiter,
)
from app.schemas.room import RoomCreate, RoomJoin, RoomPublic, RoomSession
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
async def join_room(room: RoomFromCode, data: RoomJoin) -> RoomSession:
    """Exchange the password (if the room has one) for an access token."""
    try:
        return await room_service.join_room(room, data.password)
    except room_service.WrongPassword:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong password.")

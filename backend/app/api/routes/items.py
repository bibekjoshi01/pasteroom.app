import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import ROOM_GONE, DbSession, RoomMember, Storage, items_limiter, limit
from app.core.config import get_settings
from app.core.limits import SENDER_MAX
from app.core.text import clean_line
from app.schemas.item import ItemOut, TextItemCreate, TextItemUpdate
from app.schemas.room import check_expiry
from app.services import items as item_service
from app.storage import FileTooLarge

router = APIRouter(prefix="/rooms/{code}/items", tags=["items"])

ITEM_GONE = "This item doesn't exist or has expired."


SHARING_CLOSED = "Only the room's admin can share right now. You can still view, copy and download."

ShareError = item_service.RoomFull | item_service.OutOfSpace | item_service.RoomGone | item_service.SharingClosed


def _http_error(e: ShareError) -> HTTPException:
    """Business errors from the items service, as HTTP responses."""
    if isinstance(e, item_service.SharingClosed):
        return HTTPException(status.HTTP_403_FORBIDDEN, SHARING_CLOSED)
    if isinstance(e, item_service.RoomFull):
        return HTTPException(status.HTTP_409_CONFLICT, e.message)
    if isinstance(e, item_service.OutOfSpace):
        return HTTPException(
            status.HTTP_507_INSUFFICIENT_STORAGE, "The server is low on storage space. Please try again later."
        )
    return HTTPException(status.HTTP_404_NOT_FOUND, ROOM_GONE)


@router.get("", response_model=list[ItemOut])
async def list_items(member: RoomMember, db: DbSession) -> list[ItemOut]:
    """Everything currently shared in the room, newest first."""
    return await item_service.list_items(db, member)


@router.post("/text", response_model=ItemOut, status_code=status.HTTP_201_CREATED, dependencies=[limit(items_limiter)])
async def share_text(member: RoomMember, data: TextItemCreate, db: DbSession) -> ItemOut:
    try:
        return await item_service.add_text(db, member, data, get_settings().max_room_items)
    except (item_service.RoomFull, item_service.RoomGone, item_service.SharingClosed) as e:
        raise _http_error(e) from e


@router.post("/file", response_model=ItemOut, status_code=status.HTTP_201_CREATED, dependencies=[limit(items_limiter)])
async def share_file(
    member: RoomMember,
    db: DbSession,
    storage: Storage,
    file: Annotated[UploadFile, File()],
    sender: Annotated[str, Form(min_length=1, max_length=SENDER_MAX)],
    expires_in: Annotated[int, Form()],
    batch_id: Annotated[uuid.UUID | None, Form()] = None,
) -> ItemOut:
    settings = get_settings()
    max_bytes = settings.max_upload_bytes
    too_large = HTTPException(
        status.HTTP_413_CONTENT_TOO_LARGE, f"Files can be at most {max_bytes // (1024 * 1024)} MB."
    )
    try:
        check_expiry(expires_in)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"expires_in {e}")
    sender = clean_line(sender).strip() or "Someone"
    try:
        return await item_service.add_file(
            db,
            storage,
            member,
            file,
            sender,
            expires_in,
            max_bytes=max_bytes,
            max_items=settings.max_room_items,
            max_room_bytes=settings.max_room_bytes,
            min_free_bytes=settings.min_free_disk_bytes,
            batch_id=batch_id,
        )
    except FileTooLarge:
        raise too_large
    except (
        item_service.RoomFull,
        item_service.OutOfSpace,
        item_service.RoomGone,
        item_service.SharingClosed,
    ) as e:
        raise _http_error(e) from e
    finally:
        await file.close()  # removes the parser's temporary copy right away


@router.get("/{item_id}/file")
async def download_file(member: RoomMember, item_id: uuid.UUID, db: DbSession, storage: Storage) -> FileResponse:
    item = await item_service.get_item(db, member.room, item_id)
    if item is None or item.kind != "file":
        raise HTTPException(status.HTTP_404_NOT_FOUND, ITEM_GONE)
    path = storage.path_for(member.room.id, item.id)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, ITEM_GONE)
    # Always "attachment": a shared .html file must never render on our domain,
    # or it could run scripts as us (stored XSS).
    return FileResponse(
        path,
        filename=item.file_name,
        media_type="application/octet-stream",
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.patch("/{item_id}", response_model=ItemOut)
async def edit_item(
    member: RoomMember,
    item_id: uuid.UUID,
    data: TextItemUpdate,
    db: DbSession,
) -> ItemOut:
    """Edit a text item only if you are its original author."""
    item = await item_service.get_item(db, member.room, item_id)

    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ITEM_GONE)

    if not item_service.can_edit(item, member):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "You can only edit your own text items.",
        )

    return await item_service.edit_text(db, item, data.text, member)

@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(member: RoomMember, item_id: uuid.UUID, db: DbSession, storage: Storage) -> Response:
    """Delete an item for everyone in the room: your own, or any if you created the room."""
    item = await item_service.get_item(db, member.room, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ITEM_GONE)
    if not item_service.can_delete(item, member):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You can only delete your own items. The room's creator can delete any."
        )
    await item_service.delete_item(db, storage, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

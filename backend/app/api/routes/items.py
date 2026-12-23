import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import AuthorizedRoom, DbSession, Storage, items_limiter, limit
from app.core.config import get_settings
from app.core.limits import SENDER_MAX
from app.schemas.item import ItemOut, TextItemCreate
from app.schemas.room import check_expiry
from app.services import items as item_service
from app.storage import FileTooLarge

router = APIRouter(prefix="/rooms/{code}/items", tags=["items"])

ITEM_GONE = "This item doesn't exist or has expired."


@router.get("", response_model=list[ItemOut])
async def list_items(room: AuthorizedRoom, db: DbSession) -> list[ItemOut]:
    """Everything currently shared in the room, newest first."""
    return await item_service.list_items(db, room)


@router.post("/text", response_model=ItemOut, status_code=status.HTTP_201_CREATED, dependencies=[limit(items_limiter)])
async def share_text(room: AuthorizedRoom, data: TextItemCreate, db: DbSession) -> ItemOut:
    return await item_service.add_text(db, room, data)


@router.post("/file", response_model=ItemOut, status_code=status.HTTP_201_CREATED, dependencies=[limit(items_limiter)])
async def share_file(
    request: Request,
    room: AuthorizedRoom,
    db: DbSession,
    storage: Storage,
    file: Annotated[UploadFile, File()],
    sender: Annotated[str, Form(min_length=1, max_length=SENDER_MAX)],
    expires_in: Annotated[int, Form()],
) -> ItemOut:
    max_bytes = get_settings().max_upload_bytes
    too_large = HTTPException(
        status.HTTP_413_CONTENT_TOO_LARGE, f"Files can be at most {max_bytes // (1024 * 1024)} MB."
    )
    # Cheap early rejection when the client announces an oversize body.
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes + 64 * 1024:
        raise too_large
    try:
        check_expiry(expires_in)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"expires_in {e}")
    try:
        return await item_service.add_file(
            db, storage, room, file, sender.strip() or "Someone", expires_in, max_bytes
        )
    except FileTooLarge:
        raise too_large


@router.get("/{item_id}/file")
async def download_file(room: AuthorizedRoom, item_id: uuid.UUID, db: DbSession, storage: Storage) -> FileResponse:
    item = await item_service.get_item(db, room, item_id)
    if item is None or item.kind != "file":
        raise HTTPException(status.HTTP_404_NOT_FOUND, ITEM_GONE)
    path = storage.path_for(room.id, item.id)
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


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(room: AuthorizedRoom, item_id: uuid.UUID, db: DbSession, storage: Storage) -> Response:
    """Delete an item for everyone in the room."""
    item = await item_service.get_item(db, room, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ITEM_GONE)
    await item_service.delete_item(db, storage, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

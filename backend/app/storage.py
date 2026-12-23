"""Where uploaded file contents live. Only metadata goes in the database.

LocalStorage keeps files on the server's disk, which works for a single server.
To run several servers, swap in an object-storage class (S3, R2, MinIO) with
the same methods; nothing else needs to change.
"""

import shutil
import uuid
from functools import lru_cache
from pathlib import Path

import anyio
from fastapi import UploadFile

from app.core.config import get_settings

CHUNK = 1024 * 1024


class FileTooLarge(Exception):
    pass


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def path_for(self, room_id: uuid.UUID, item_id: uuid.UUID) -> Path:
        # Built only from UUIDs we generated, never from user-supplied names,
        # so a filename like "../../etc/passwd" can't escape the storage directory.
        return self.root / str(room_id) / str(item_id)

    async def save(self, room_id: uuid.UUID, item_id: uuid.UUID, upload: UploadFile, max_bytes: int) -> int:
        """Stream the upload to disk in chunks; returns its size. Never holds it all in memory."""
        path = self.path_for(room_id, item_id)
        await anyio.Path(path.parent).mkdir(parents=True, exist_ok=True)
        size = 0
        try:
            async with await anyio.open_file(path, "wb") as out:
                while chunk := await upload.read(CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise FileTooLarge
                    await out.write(chunk)
        except BaseException:
            await self.delete(room_id, item_id)  # never leave half-written files behind
            raise
        return size

    async def delete(self, room_id: uuid.UUID, item_id: uuid.UUID) -> None:
        await anyio.Path(self.path_for(room_id, item_id)).unlink(missing_ok=True)

    async def delete_room(self, room_id: uuid.UUID) -> None:
        await anyio.to_thread.run_sync(
            lambda: shutil.rmtree(self.root / str(room_id), ignore_errors=True)
        )


@lru_cache
def get_storage() -> LocalStorage:
    return LocalStorage(Path(get_settings().storage_dir))

"""Where uploaded file contents live. Only metadata goes in the database.

LocalStorage keeps files on the server's disk, which works for a single server.
To run several servers, swap in an object-storage class (S3, R2, MinIO) with
the same methods; nothing else needs to change.
"""

import contextlib
import shutil
import time
import uuid
from functools import lru_cache
from pathlib import Path

import anyio
from fastapi import UploadFile

from app.core.config import get_settings

CHUNK = 1024 * 1024


class FileTooLarge(Exception):
    pass


class StorageUnavailable(Exception):
    """The storage directory can't be written to."""


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def ensure_writable(self) -> None:
        """Create the storage directory if needed and prove we can write to it."""
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            probe = self.root / f".write-test-{uuid.uuid4().hex}"
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError as e:
            raise StorageUnavailable(f"Storage directory {self.root} is not writable: {e}") from e

    def free_bytes(self) -> int:
        return shutil.disk_usage(self.root).free

    def room_ids_older_than(self, seconds: float) -> list[uuid.UUID]:
        """Room folders on disk that haven't changed for a while (for orphan cleanup)."""
        cutoff = time.time() - seconds
        found = []
        for entry in self.root.iterdir():
            try:
                room_id = uuid.UUID(entry.name)
            except ValueError:
                continue  # not one of ours
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                found.append(room_id)
        return found

    def files_older_than(self, seconds: float) -> list[tuple[uuid.UUID, uuid.UUID]]:
        """(room id, item id) of stored files that haven't changed for a while."""
        cutoff = time.time() - seconds
        found = []
        for room_dir in self.root.iterdir():
            try:
                room_id = uuid.UUID(room_dir.name)
            except ValueError:
                continue
            if not room_dir.is_dir():
                continue
            for entry in room_dir.iterdir():
                try:
                    item_id = uuid.UUID(entry.name)
                except ValueError:
                    continue
                with contextlib.suppress(FileNotFoundError):
                    if entry.is_file() and entry.stat().st_mtime < cutoff:
                        found.append((room_id, item_id))
        return found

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

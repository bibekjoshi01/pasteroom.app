"""Infrastructure endpoints used by developers, load balancers and orchestrators."""

from typing import Annotated, Literal

import anyio
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.realtime import StreamsUnavailable, get_hub
from app.storage import LocalStorage, StorageUnavailable, get_storage

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


class ReadyResponse(BaseModel):
    status: Literal["ready"]
    database: Literal["ok"]
    storage: Literal["ok"]
    realtime: Literal["ok"]


@router.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots() -> str:
    """For when the API has its own host (api.pasteroom.app): nothing here is for crawlers."""
    return "User-agent: *\nDisallow: /\n"


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness: the process is up. Deliberately does not touch the database,
    so a database outage doesn't make an orchestrator restart healthy servers."""
    return HealthResponse(status="ok", version=get_settings().app_version)


@router.get("/ready", response_model=ReadyResponse)
async def ready(
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[LocalStorage, Depends(get_storage)],
) -> ReadyResponse:
    """Readiness: the app can do useful work, i.e. the database answers,
    uploads can be written and live updates are being received."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")
    try:
        await anyio.to_thread.run_sync(storage.ensure_writable)
    except StorageUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Storage unavailable")
    try:
        listening = get_hub().listening
    except StreamsUnavailable:
        listening = False
    if not listening:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Live updates unavailable")
    return ReadyResponse(status="ready", database="ok", storage="ok", realtime="ok")

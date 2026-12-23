"""Infrastructure endpoints used by developers, load balancers and orchestrators."""

from datetime import datetime
from typing import Annotated, Literal

import anyio
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import limit_health
from app.core.config import get_settings
from app.db.session import get_db
from app.realtime import StreamsUnavailable, get_hub
from app.services import cleanup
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
    # Reported, but never makes this endpoint fail: a stuck cleanup job is no reason
    # to take a server that can serve requests out of the load balancer.
    cleanup: cleanup.State


class CleanupResponse(BaseModel):
    status: cleanup.State
    last_success_at: datetime | None
    last_run_at: datetime | None
    consecutive_failures: int
    last_error: str | None
    backlog: bool
    rooms_deleted: int
    items_deleted: int


@router.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots() -> str:
    """For when the API has its own host (api.pasteroom.app): nothing here is for crawlers."""
    return "User-agent: *\nDisallow: /\n"


@router.get("/health", response_model=HealthResponse, dependencies=[limit_health()])
def health() -> HealthResponse:
    """Liveness: the process is up. Deliberately does not touch the database,
    so a database outage doesn't make an orchestrator restart healthy servers."""
    return HealthResponse(status="ok", version=get_settings().app_version)


@router.get("/ready", response_model=ReadyResponse, dependencies=[limit_health()])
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
    return ReadyResponse(status="ready", database="ok", storage="ok", realtime="ok", cleanup=cleanup.status.state())


@router.get(
    "/health/cleanup",
    response_model=CleanupResponse,
    responses={503: {"model": CleanupResponse, "description": "Cleanup is failing or stuck"}},
    dependencies=[limit_health()],
)
def cleanup_health() -> JSONResponse:
    """For monitoring: 503 when the cleanup job keeps failing or hasn't succeeded
    for a while, so expired rooms aren't being deleted. Point an uptime check here.
    Each API process reports its own job; any of them failing is worth a look."""
    job = cleanup.status
    body = CleanupResponse(
        status=job.state(),
        last_success_at=job.last_success_at,
        last_run_at=job.last_run_at,
        consecutive_failures=job.consecutive_failures,
        last_error=job.last_error,
        backlog=job.backlog,
        rooms_deleted=job.rooms_deleted,
        items_deleted=job.items_deleted,
    )
    code = status.HTTP_503_SERVICE_UNAVAILABLE if body.status == "degraded" else status.HTTP_200_OK
    return JSONResponse(body.model_dump(mode="json"), status_code=code)

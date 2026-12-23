"""Infrastructure endpoints used by developers, load balancers and orchestrators."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


class ReadyResponse(BaseModel):
    status: Literal["ready"]
    database: Literal["ok"]


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness: the process is up. Deliberately does not touch the database,
    so a database outage doesn't make an orchestrator restart healthy servers."""
    return HealthResponse(status="ok", version=get_settings().app_version)


@router.get("/ready", response_model=ReadyResponse)
async def ready(db: Annotated[AsyncSession, Depends(get_db)]) -> ReadyResponse:
    """Readiness: the app can do useful work, i.e. the database answers."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable")
    return ReadyResponse(status="ready", database="ok")

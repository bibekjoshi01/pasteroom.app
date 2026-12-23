"""Liveness endpoint used by developers, load balancers and container orchestrators."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Report that the process is up and able to serve requests."""
    return HealthResponse(status="ok", version=get_settings().app_version)

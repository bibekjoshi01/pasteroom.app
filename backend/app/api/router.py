"""Collects every route module into one router that main.py mounts."""

from fastapi import APIRouter

from app.api.routes import health, items, polls, rooms

api_router = APIRouter()

# Infrastructure endpoints live at the root and don't change with API versions.
api_router.include_router(health.router)

# Feature endpoints are versioned so a breaking change can ship as /api/v2.
v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(rooms.router)
v1_router.include_router(items.router)
v1_router.include_router(polls.router)
api_router.include_router(v1_router)

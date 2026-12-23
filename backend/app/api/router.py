"""Collects every route module into one router that main.py mounts."""

from fastapi import APIRouter

from app.api.routes import health

api_router = APIRouter()
api_router.include_router(health.router)

# Feature routers (workspaces, notes, files...) will be added here under /api/v1.

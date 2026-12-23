"""FastAPI application entry point.

Run with:  uvicorn app.main:app --reload
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.db.session import SessionLocal, engine
from app.services.cleanup import run_cleanup_forever
from app.storage import get_storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once at startup (before yield) and once at shutdown (after)."""
    settings = get_settings()
    cleanup = None
    if settings.cleanup_interval_seconds > 0:
        cleanup = asyncio.create_task(
            run_cleanup_forever(SessionLocal, get_storage(), settings.cleanup_interval_seconds)
        )
    yield
    if cleanup is not None:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
        # Interactive docs are handy in development, but no need to publish them.
        docs_url="/docs" if settings.environment == "development" else None,
        redoc_url=None,
    )

    # Browsers block cross-origin requests (localhost:3000 -> localhost:8000)
    # unless the server explicitly allows that origin.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,  # we authenticate with a header token, not cookies
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition", "Retry-After"],
    )

    app.include_router(api_router)
    return app


app = create_app()

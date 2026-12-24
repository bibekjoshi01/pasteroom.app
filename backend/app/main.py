"""FastAPI application entry point.

Run with:  uvicorn app.main:app --reload
"""

import asyncio
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import Scope

from app.api.router import api_router
from app.core.config import get_settings
from app.core.middleware import BodySizeLimitMiddleware, ResponseHeadersMiddleware
from app.db.session import SessionLocal, engine
from app.core.redis import close_redis, get_redis, redis_enabled
from app.realtime import MemoryBus, RedisBus, RoomEvents, set_hub
from app.services.cleanup import run_cleanup_forever
from app.storage import get_storage

logging.basicConfig(
    level=get_settings().log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("app")

# JSON bodies (room details, shared text) are small; only file uploads are big.
JSON_BODY_LIMIT = 1024 * 1024  # 1 MB: fits the 100,000-character text limit, even fully escaped
MULTIPART_OVERHEAD = 1024 * 1024  # form fields and boundaries around the file
_UPLOAD_PATH = re.compile(r"^/api/v1/rooms/[^/]+/items/file$")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once at startup (before yield) and once at shutdown (after)."""
    settings = get_settings()
    # Fail at startup, not on the first upload, if the storage folder is unusable.
    get_storage().ensure_writable()
    # Production shares events through Redis; development delivers in-process.
    bus = RedisBus(get_redis) if redis_enabled() else MemoryBus()
    log.info("Realtime and rate limits: %s", "Redis" if redis_enabled() else "in memory (development)")
    hub = RoomEvents(
        bus,
        SessionLocal,
        max_streams=settings.realtime_max_streams,
        max_streams_per_client=settings.realtime_max_streams_per_client,
        max_streams_per_member=settings.realtime_max_streams_per_member,
    )
    await hub.start()
    set_hub(hub)
    cleanup = None
    if settings.cleanup_interval_seconds > 0:
        cleanup = asyncio.create_task(
            run_cleanup_forever(
                SessionLocal,
                get_storage(),
                settings.cleanup_interval_seconds,
                batch_size=settings.cleanup_batch_size,
                budget_seconds=settings.cleanup_max_run_seconds,
                orphan_interval=settings.cleanup_orphan_interval_seconds,
            )
        )
    yield
    # Uvicorn first waits (up to --timeout-graceful-shutdown) for open requests,
    # event streams included, then cancels them; clients reconnect elsewhere.
    set_hub(None)
    await hub.stop()
    if cleanup is not None:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
    await close_redis()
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
    def body_limit(scope: Scope) -> int:
        if scope["method"] == "POST" and _UPLOAD_PATH.match(scope["path"]):
            return settings.max_upload_bytes + MULTIPART_OVERHEAD
        return JSON_BODY_LIMIT

    def too_large(limit: int) -> str:
        if limit > JSON_BODY_LIMIT:
            return f"Files can be at most {settings.max_upload_bytes // (1024 * 1024)} MB."
        return "Request is too large."

    # Middleware added last runs first. CORS must be outermost so that even a
    # 413 from the size limit carries CORS headers the browser will accept.
    app.add_middleware(BodySizeLimitMiddleware, limit_for=body_limit, message=too_large)
    app.add_middleware(ResponseHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,  # we authenticate with a header token, not cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],  # every method a route uses
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition", "Retry-After", "X-Request-ID"],
    )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Full details go to the log; the client gets a generic message in the
        # same {"detail": ...} shape as every other error, never a traceback.
        request_id = getattr(request.state, "request_id", "-")
        log.exception("Unhandled error [request %s] %s %s", request_id, request.method, request.url.path)
        return JSONResponse(
            {"detail": f"Something went wrong on our side. Please try again. (Ref: {request_id})"},
            status_code=500,
            headers={"X-Request-ID": request_id, "Cache-Control": "no-store"},
        )

    app.include_router(api_router)
    return app


app = create_app()

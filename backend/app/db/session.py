"""Database engine and per-request session handling."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

# One engine per process. It owns a pool of reusable connections, so we don't
# pay the cost of opening a new Postgres connection on every request.
engine = create_async_engine(
    get_settings().database_url,
    pool_pre_ping=True,  # discard connections that died while idle
    echo=False,
)

# expire_on_commit=False keeps objects readable after commit. With async
# sessions, touching an expired attribute would trigger a lazy load and fail.
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, always closed afterwards."""
    async with SessionLocal() as session:
        yield session

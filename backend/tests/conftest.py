"""Test fixtures. Tests run against a real PostgreSQL database (localshare_test),
not a fake, so queries and constraints behave exactly as in production."""

import asyncio
import os
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

# Settings are read once at import, so configure them before importing the app.
os.environ["CLEANUP_INTERVAL_SECONDS"] = "0"  # tests run cleanup explicitly
os.environ["RATE_LIMIT_ENABLED"] = "true"  # tests check the limits, whatever .env says
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://localshare:localshare@localhost:5432/localshare_test",
)
# The whole app (its engine, and the realtime listener) uses the test database.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app import models  # noqa: E402,F401  (registers tables)
from app.api import deps  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.core.redis import close_redis  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.storage import LocalStorage, get_storage  # noqa: E402


# NullPool: no connection is reused across event loops (TestClient runs its own).
test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
TestSession = async_sessionmaker(test_engine, expire_on_commit=False)


async def _override_get_db() -> AsyncIterator[AsyncSession]:
    async with TestSession() as session:
        yield session


async def _create_tables() -> None:
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def _truncate_tables() -> None:
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with test_engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {names} CASCADE"))


async def _reset_limiters() -> None:
    for limiter in deps.ALL_LIMITERS:
        await limiter.reset()
    # Redis clients are tied to the event loop that made them; each test (and each
    # run()) uses its own loop, so start the next one with a fresh client.
    await close_redis()


def run(coro):
    """Run async code (direct database access) from a sync test."""
    return asyncio.run(coro)


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    run(_create_tables())


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    run(_reset_limiters())
    yield
    run(_truncate_tables())


@pytest.fixture
def storage() -> Iterator[LocalStorage]:
    with tempfile.TemporaryDirectory() as tmp:
        yield LocalStorage(Path(tmp))


@pytest.fixture
def client(storage: LocalStorage) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


HOUR = 3600


@pytest.fixture
def make_room(client: TestClient) -> Callable[..., dict]:
    """Create a room through the API; returns the session (room + token)."""

    def _make(name: str = "Lab", expires_in: int = HOUR, **extra) -> dict:
        response = client.post("/api/v1/rooms", json={"name": name, "expires_in": expires_in, **extra})
        assert response.status_code == 201, response.text
        return response.json()

    return _make


def auth(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['token']}"}

"""Production mode: Redis-backed rate limits and live-update fan-out.

Uses database 15 of a local Redis (or TEST_REDIS_URL) and only keys under the
pasteroom: prefix; skipped when no Redis is reachable.
"""

import asyncio
import json
import os
import uuid
from collections.abc import AsyncIterator

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from redis.asyncio import Redis

from app.core import rate_limit
from app.core.config import Settings
from app.core.rate_limit import RedisRateLimiter
from app.realtime import RedisBus, RoomEvents
from tests.conftest import TestSession, run

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")


async def _reachable() -> bool:
    client = Redis.from_url(TEST_REDIS_URL, socket_connect_timeout=1)
    try:
        return bool(await client.ping())
    except Exception:
        return False
    finally:
        await client.aclose()


pytestmark = pytest.mark.skipif(not run(_reachable()), reason="no Redis at TEST_REDIS_URL")


async def _with_redis(url: str = TEST_REDIS_URL) -> AsyncIterator[Redis]:
    client = Redis.from_url(url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
    try:
        yield client
    finally:
        async for key in client.scan_iter(match="pasteroom:rl:test-*"):
            await client.delete(key)
        await client.aclose()


def test_processes_share_one_count(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        async for client in _with_redis():
            monkeypatch.setattr(rate_limit, "get_redis", lambda: client)
            name = f"test-{uuid.uuid4().hex[:8]}"
            # Two limiters with the same name = the same limit in two API processes.
            process_a, process_b = RedisRateLimiter(name, 4, 60), RedisRateLimiter(name, 4, 60)
            for limiter in (process_a, process_b, process_a, process_b):
                await limiter.check("10.0.0.1")
            with pytest.raises(HTTPException) as refused:
                await process_a.check("10.0.0.1")
            assert refused.value.status_code == 429
            assert 1 <= int(refused.value.headers["Retry-After"]) <= 60
            await process_b.check("10.0.0.2")  # other clients are unaffected

    run(scenario())


def test_redis_outage_falls_back_to_local_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2, socket_timeout=0.2)
        monkeypatch.setattr(rate_limit, "get_redis", lambda: dead)
        limiter = RedisRateLimiter("test-outage", 3, 60)
        for _ in range(3):
            await limiter.check("10.0.0.1")  # Redis is down, but requests still go through...
        with pytest.raises(HTTPException):
            await limiter.check("10.0.0.1")  # ...and the limit still holds (per process)
        await dead.aclose()

    run(scenario())


def test_events_reach_streams_on_every_process() -> None:
    async def scenario() -> None:
        async for client in _with_redis():
            hubs = [
                RoomEvents(
                    RedisBus(lambda: client),
                    TestSession,
                    max_streams=10,
                    max_streams_per_client=10,
                    max_streams_per_member=10,
                )
                for _ in range(2)  # two API processes
            ]
            for hub in hubs:
                await hub.start()
            try:
                room = uuid.uuid4()
                on_a = hubs[0].subscribe(room, "m1", False, "1.1.1.1")
                on_b = hubs[1].subscribe(room, "m2", True, "2.2.2.2")
                # Announced on process A only:
                hubs[0].bus.send(json.dumps({"r": str(room), "e": "item.deleted", "i": "item-1"}))
                for sub in (on_a, on_b):
                    assert await asyncio.wait_for(sub.queue.get(), 3) == ("item.deleted", '{"id": "item-1"}')
            finally:
                for hub in hubs:
                    await hub.stop()

    run(scenario())


def test_production_requires_redis() -> None:
    with pytest.raises(ValidationError, match="REDIS_URL is required"):
        Settings(environment="production", secret_key="x" * 40, redis_url=None)
    Settings(environment="production", secret_key="x" * 40, redis_url="redis://localhost:6379/0")

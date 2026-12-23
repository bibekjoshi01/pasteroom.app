"""The shared Redis connection (production). Development runs without Redis.

Everything PasteRoom stores in Redis is short-lived and rebuildable: rate-limit
counters and live-update messages. Losing Redis degrades gracefully (see
rate_limit.py and realtime.py); it never loses rooms or items, which live in
Postgres.
"""

import asyncio
import weakref

from redis.asyncio import Redis

from app.core.config import get_settings

# Every key we write starts with this, so a shared Redis stays tidy.
KEY_PREFIX = "pasteroom:"

# One client per event loop: a server process has exactly one, but asyncio
# connections can't be shared across loops (tests and tools run several).
_clients: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Redis]" = weakref.WeakKeyDictionary()


def redis_enabled() -> bool:
    return bool(get_settings().redis_url)


def get_redis() -> Redis:
    """The client (and connection pool) for the running event loop, created on first use."""
    loop = asyncio.get_running_loop()
    client = _clients.get(loop)
    if client is None:
        settings = get_settings()
        assert settings.redis_url, "REDIS_URL is not set"
        client = _clients[loop] = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,  # a slow Redis must not stall requests
            health_check_interval=30,
            client_name="pasteroom",  # easy to spot in CLIENT LIST
            max_connections=settings.redis_max_connections,
        )
    return client


async def close_redis() -> None:
    """Close the running loop's client (at shutdown)."""
    client = _clients.pop(asyncio.get_running_loop(), None)
    if client is not None:
        await client.aclose()

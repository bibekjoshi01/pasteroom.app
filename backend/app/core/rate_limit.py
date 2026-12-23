"""Sliding-window rate limits per client IP.

Two backends with the same behaviour:

- In memory (development): counts live in this process.
- Redis (production): counts are shared by every API process and server, and
  survive restarts. One atomic Lua script per check, so concurrent requests
  can't both slip under the limit.

If Redis is unreachable, checks fall back to this process's in-memory counts
and log a warning: limits stay on (looser across processes) rather than either
blocking everyone or switching protection off, e.g. for password guessing.
"""

import logging
import time
import uuid
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status
from redis.exceptions import RedisError

from app.core.redis import KEY_PREFIX, get_redis, redis_enabled

log = logging.getLogger("app.rate_limit")

# Forget clients that have gone quiet at most this often, so memory stays
# proportional to recently active clients rather than every IP ever seen.
_SWEEP_EVERY_SECONDS = 60
# Log a Redis outage at most this often, not on every request.
_WARN_EVERY_SECONDS = 30

TOO_MANY = "Too many attempts. Please wait a few minutes and try again."


def _too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY, headers={"Retry-After": str(max(1, retry_after))}
    )


class MemoryRateLimiter:
    """Counts in this process's memory. Correct with a single process."""

    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._last_sweep = time.monotonic()

    def _sweep(self, now: float) -> None:
        cutoff = now - self.window
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= cutoff]:
            del self._hits[key]
        self._last_sweep = now

    def hit(self, key: str) -> int | None:
        """Record a request. Returns None if allowed, else seconds until it would be."""
        now = time.monotonic()
        if now - self._last_sweep >= _SWEEP_EVERY_SECONDS:
            self._sweep(now)
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return int(hits[0] + self.window - now) + 1
        hits.append(now)
        return None

    async def check(self, key: str) -> None:
        retry_after = self.hit(key)
        if retry_after is not None:
            raise _too_many(retry_after)

    async def reset(self) -> None:
        self._hits.clear()

    def __len__(self) -> int:
        """Number of clients currently tracked."""
        return len(self._hits)


# KEYS[1] = the client's sorted set of request times.
# ARGV = now (ms), window (ms), limit, unique member for this request.
# Returns 0 if allowed, else milliseconds until the oldest hit leaves the window.
_SLIDING_WINDOW = """
local key, now, window, limit = KEYS[1], tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
if redis.call('ZCARD', key) >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return math.max(1, tonumber(oldest[2]) + window - now)
end
redis.call('ZADD', key, now, ARGV[4])
redis.call('PEXPIRE', key, window)
return 0
"""


class RedisRateLimiter:
    """Counts in Redis, shared by every process. Falls back to memory if Redis fails."""

    def __init__(self, name: str, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._prefix = f"{KEY_PREFIX}rl:{name}:"
        self._fallback = MemoryRateLimiter(limit, window_seconds)
        self._last_warning = 0.0

    async def check(self, key: str) -> None:
        try:
            # Registering only hashes the script locally (EVALSHA, loaded on first
            # use). Not cached: a Script keeps the client it was made with.
            script = get_redis().register_script(_SLIDING_WINDOW)
            wait_ms = int(
                await script(
                    keys=[self._prefix + key],
                    args=[int(time.time() * 1000), int(self.window * 1000), self.limit, uuid.uuid4().hex],
                )
            )
        except RedisError:
            now = time.monotonic()
            if now - self._last_warning >= _WARN_EVERY_SECONDS:
                self._last_warning = now
                log.warning("Redis unavailable: rate limits use this process's counts for now", exc_info=True)
            await self._fallback.check(key)
            return
        if wait_ms:
            raise _too_many(-(-wait_ms // 1000))  # round up to whole seconds

    async def reset(self) -> None:
        await self._fallback.reset()
        redis = get_redis()
        async for key in redis.scan_iter(match=self._prefix + "*", count=500):
            await redis.delete(key)


RateLimiter = MemoryRateLimiter | RedisRateLimiter


def make_limiter(name: str, limit: int, window_seconds: float) -> RateLimiter:
    """Redis when REDIS_URL is set (production), otherwise in memory (development)."""
    if redis_enabled():
        return RedisRateLimiter(name, limit, window_seconds)
    return MemoryRateLimiter(limit, window_seconds)


def client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers so this is the
    # real client address rather than the proxy's.
    return request.client.host if request.client else "unknown"

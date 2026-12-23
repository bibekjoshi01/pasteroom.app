"""A small in-memory sliding-window rate limiter.

Limitation: counts live in this process's memory, so with several server
processes each keeps its own count, and a restart resets them. When we add
Redis, this moves there so all processes share one count.
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


# Forget clients that have gone quiet at most this often, so memory stays
# proportional to recently active clients rather than every IP ever seen.
_SWEEP_EVERY_SECONDS = 60


class RateLimiter:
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

    def check(self, key: str) -> None:
        now = time.monotonic()
        if now - self._last_sweep >= _SWEEP_EVERY_SECONDS:
            self._sweep(now)
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            retry_after = int(hits[0] + self.window - now) + 1
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many attempts. Please wait a few minutes and try again.",
                headers={"Retry-After": str(retry_after)},
            )
        hits.append(now)

    def reset(self) -> None:
        self._hits.clear()

    def __len__(self) -> int:
        """Number of clients currently tracked."""
        return len(self._hits)


def client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers so this is the
    # real client address rather than the proxy's.
    return request.client.host if request.client else "unknown"

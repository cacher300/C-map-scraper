from __future__ import annotations

import asyncio
import time


class RateLimiter:
    def __init__(self, rate_per_second: float) -> None:
        self._interval = 1.0 / max(rate_per_second, 0.001)
        self._lock = asyncio.Lock()
        self._next_at = 0.0

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if self._next_at > now:
                await asyncio.sleep(self._next_at - now)
            self._next_at = max(now, self._next_at) + self._interval

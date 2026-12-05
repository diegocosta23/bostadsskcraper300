"""Per-source asynchronous minimum-interval limiter."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable


class AsyncRateLimiter:
    """Serialize requests for each source and enforce its configured interval."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._clock = clock
        self._sleep = sleep
        self._locks: dict[tuple[int, str], asyncio.Lock] = {}
        self._last_request: dict[str, float] = {}

    async def wait(self, source_id: str, minimum_interval_seconds: float) -> None:
        """Wait until one request for this source may safely begin."""
        loop_id = id(asyncio.get_running_loop())
        lock = self._locks.setdefault((loop_id, source_id), asyncio.Lock())
        async with lock:
            interval = max(0.0, minimum_interval_seconds)
            previous = self._last_request.get(source_id)
            if previous is not None:
                delay = interval - (self._clock() - previous)
                if delay > 0:
                    await self._sleep(delay)
            self._last_request[source_id] = self._clock()

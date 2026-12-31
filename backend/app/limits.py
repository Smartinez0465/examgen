"""Per-user rate limits (sliding window)."""
import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException


class RateLimiter:
    # ponytail: in-memory and single-process, so counts reset on restart;
    # move to Redis or the database if there's ever more than one process.
    def __init__(self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window_s, self.clock = limit, window_s, clock
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()   # sync routes run in a thread pool

    def check(self, key: str) -> None:
        """Record one request for `key`, or raise 429. Refused requests are not recorded."""
        with self._lock:
            now = self.clock()
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window_s:
                hits.popleft()
            if len(hits) >= self.limit:
                minutes = max(1, math.ceil((hits[0] + self.window_s - now) / 60))
                raise HTTPException(429, f"Too many requests. Try again in {minutes} minutes.")
            hits.append(now)

from collections import deque
from threading import Lock
import time
from typing import Callable, Deque, Dict, Tuple


class SlidingWindowRateLimiter:
    """
    Thread-safe in-memory sliding-window rate limiter keyed by user/client ID.
    Returns (allowed, retry_after_seconds).
    """

    def __init__(
        self,
        *,
        max_attempts: int = 5,
        window_seconds: int = 60,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_attempts = max(1, int(max_attempts))
        self.window_seconds = max(1, int(window_seconds))
        self._clock = clock
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = Lock()

    def check_and_record(
        self,
        key: str,
        *,
        max_attempts: int | None = None,
        window_seconds: int | None = None,
    ) -> Tuple[bool, int]:
        limit = max(1, int(max_attempts)) if max_attempts is not None else self.max_attempts
        window = (
            max(1, int(window_seconds))
            if window_seconds is not None
            else self.window_seconds
        )
        now = self._clock()
        cutoff = now - window

        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int(window - (now - bucket[0])) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


reservation_rate_limiter = SlidingWindowRateLimiter()

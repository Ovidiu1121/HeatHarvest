"""In-memory rate limits and a global daily cap. Enough for a single-process local or demo server."""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import date, datetime, timezone


class RateLimiter:
    def __init__(
        self,
        per_client_per_minute: int,
        per_client_per_day: int,
        daily_cap: int,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = lambda: datetime.now(timezone.utc).date(),
    ) -> None:
        self.per_minute = per_client_per_minute
        self.per_day = per_client_per_day
        self.daily_cap = daily_cap
        self._clock = clock
        self._today = today
        self._lock = threading.Lock()
        self._recent: dict[str, deque[float]] = defaultdict(deque)
        self._day = today()
        self._per_client_today: dict[str, int] = defaultdict(int)
        self._total_today = 0

    def allow(self, client: str) -> bool:
        """Count one request for the client, or refuse it without counting."""
        with self._lock:
            today = self._today()
            if today != self._day:
                self._day, self._total_today = today, 0
                self._per_client_today.clear()
            now = self._clock()
            recent = self._recent[client]
            while recent and now - recent[0] >= 60:
                recent.popleft()
            if (len(recent) >= self.per_minute or self._per_client_today[client] >= self.per_day
                    or self._total_today >= self.daily_cap):
                return False
            recent.append(now)
            self._per_client_today[client] += 1
            self._total_today += 1
            return True

"""Per-minute sliding window and per-search call rate limiter for Google Places."""

from __future__ import annotations

import threading
import time
from collections import deque


class PlacesRateLimiter:
    """Enforce per-minute SKU caps and per-search call limits."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._minute_windows: dict[tuple[str, str], deque[float]] = {}
        self._search_counts: dict[str, int] = {}

    def check_and_consume(
        self,
        *,
        billing_account_ref: str,
        sku_id: str,
        minute_limit: int | None = None,
        search_id: str | None = None,
        per_search_limit: int | None = None,
        now_monotonic: float | None = None,
    ) -> tuple[bool, str]:
        now = now_monotonic if now_monotonic is not None else time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            if search_id and per_search_limit is not None:
                used_search = self._search_counts.get(search_id, 0)
                if used_search >= per_search_limit:
                    return False, f"per_search_limit_reached:{per_search_limit}"

            key = (billing_account_ref, sku_id)
            window = self._minute_windows.setdefault(key, deque())
            while window and window[0] <= cutoff:
                window.popleft()
            if minute_limit is not None and len(window) >= minute_limit:
                return False, f"minute_limit_reached:{minute_limit}"

            window.append(now)
            if search_id:
                self._search_counts[search_id] = self._search_counts.get(search_id, 0) + 1
            return True, ""

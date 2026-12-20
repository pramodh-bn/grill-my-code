"""In-memory usage caps for the public API. One process only; counts reset on restart."""

from __future__ import annotations

import os
from threading import Lock
from time import monotonic

HOUR = 60 * 60
DAY = 24 * HOUR


class Limiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}
        self._lock = Lock()

    def allow(self, buckets: list[tuple[str, int, int]]) -> bool:
        """Record one hit in every (key, limit, window) bucket, or none if any is full."""
        now = monotonic()
        with self._lock:
            for key in [k for k, hits in self._hits.items() if not hits or now - hits[-1] >= DAY]:
                del self._hits[key]
            live = []
            for key, limit, window in buckets:
                hits = [t for t in self._hits.get(key, ()) if now - t < window]
                if len(hits) >= limit:
                    return False
                live.append((key, hits))
            for key, hits in live:
                self._hits[key] = hits + [now]
        return True

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


def buckets(action: str, client: str) -> list[tuple[str, int, int]]:
    """Per-visitor hourly and site-wide daily caps for one paid action."""
    per_hour, per_day = {"interview": (10, 100), "sandbox": (5, 25)}[action]
    name = action.upper()
    return [
        (f"{action}:{client}", int(os.environ.get(f"GRILL_{name}_PER_HOUR", per_hour)), HOUR),
        (f"{action}:all", int(os.environ.get(f"GRILL_{name}_PER_DAY", per_day)), DAY),
    ]

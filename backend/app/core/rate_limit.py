"""Guest rate limiting: 5 analyses per hour per IP (FR-007).

Uses Redis when available (shared between API processes). If Redis is disabled or
unreachable it falls back to an in-process counter, so local runs never break.
"""
import logging
import threading
import time

from app.core.config import get_settings

log = logging.getLogger(__name__)
WINDOW_SECONDS = 3600


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self._redis = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        s = get_settings()
        if not s.redis_enabled:
            return None
        try:
            import redis

            client = redis.from_url(s.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
            client.ping()
            self._redis = client
        except Exception as exc:  # noqa: BLE001 - any failure means "use the fallback"
            log.warning("Redis unavailable for rate limiting, using in-memory counter: %s", exc)
        return self._redis

    def redis_ok(self) -> bool:
        """True when Redis answered at start-up. Used to decide between Celery and in-process jobs."""
        return self._get_redis() is not None

    def hit(self, key: str, limit: int) -> tuple[bool, int]:
        """Register one request. Returns (allowed, retry_after_seconds)."""
        r = self._get_redis()
        if r is not None:
            try:
                rk = f"rl:{key}"
                count = r.incr(rk)
                if count == 1:
                    r.expire(rk, WINDOW_SECONDS)
                ttl = r.ttl(rk)
                return count <= limit, max(int(ttl), 1)
            except Exception as exc:  # noqa: BLE001
                log.warning("Redis rate-limit error, falling back: %s", exc)
        now = time.time()
        with self._lock:
            hits = [t for t in self._hits.get(key, []) if now - t < WINDOW_SECONDS]
            if len(hits) >= limit:
                self._hits[key] = hits
                return False, int(WINDOW_SECONDS - (now - hits[0])) + 1
            hits.append(now)
            self._hits[key] = hits
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
        self._redis_checked = False
        self._redis = None


limiter = RateLimiter()

"""Fixed-window rate limits in Redis (SECURITY_PRIVACY.md §2). If Redis is down the request is allowed and the
failure logged: availability of check-in matters more than a perfect limit, and nginx limits come on top."""

from __future__ import annotations

import logging
import time
from functools import lru_cache

import redis

from app.config import get_settings
from app.errors import AppError

log = logging.getLogger(__name__)


@lru_cache
def _client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.3, socket_connect_timeout=0.3)


def hit(bucket: str, ident: str | None, limit: int, window_s: int) -> None:
    """Count one request; raise RATE_LIMITED when `limit` is exceeded within the window. `ident` is an IP, never
    personal data."""
    if not ident:
        return
    key = f"rl:{bucket}:{ident}:{int(time.time()) // window_s}"
    try:
        pipe = _client().pipeline()
        pipe.incr(key)
        pipe.expire(key, window_s)
        count = pipe.execute()[0]
    except redis.RedisError:
        log.warning("rate limiter unavailable for %s", bucket)
        return
    if count > limit:
        raise AppError("RATE_LIMITED", "Too many checks from this connection. Please try again later.", 429)

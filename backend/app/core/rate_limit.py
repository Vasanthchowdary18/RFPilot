"""Redis-based fixed-window rate limiter.

Usage in a route handler:
    _LIMITER = RateLimiter(max_calls=20, window_seconds=60)

    @router.post("")
    async def my_route(...):
        await _LIMITER.check(user_id)
        ...

How it works:
  Key: rl:{user_id}:{window_seconds}:{window_bucket}
  window_bucket = unix_timestamp // window_seconds  (resets each window)
  INCR and EXPIRE run in one Redis transaction.

Why fixed-window?
  Simple and predictable. Sliding-window is more accurate but needs a sorted
  set per user. Fixed-window is fine for protecting free-tier LLM quota.
"""

import time

from app.config import settings
from app.core.errors import AppError
from app.db.redis import get_redis


class RateLimiter:
    def __init__(self, max_calls: int, window_seconds: int) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds

    async def check(self, user_id: str) -> None:
        """Raise 429 AppError if the user has exceeded the rate limit."""
        redis = get_redis()
        bucket = int(time.time()) // self.window_seconds
        key = f"rl:{user_id}:{self.window_seconds}:{bucket}"

        async with redis.pipeline(transaction=True) as pipe:
            count, _ = await pipe.incr(key).expire(key, self.window_seconds * 2).execute()

        if count > self.max_calls:
            raise AppError(
                "RATE_LIMITED",
                f"Too many requests. Max {self.max_calls} per {self.window_seconds}s.",
                status_code=429,
            )


# Shared limiters — one instance per endpoint budget.
# Adjust numbers based on free-tier LLM quotas.
ASK_LIMITER = RateLimiter(max_calls=20, window_seconds=60)  # 20 RAG calls / min
REPORT_LIMITER = RateLimiter(max_calls=5, window_seconds=86400)  # 5 reports / day
LOGIN_LIMITER = RateLimiter(12, 60)
SIGNUP_LIMITER = RateLimiter(5, 3600)


async def limit_model_call() -> None:
    if settings.production:
        await RateLimiter(settings.ai_calls_per_day, 86400).check("global:model")


async def limit_upload(uid: str) -> None:
    await RateLimiter(settings.uploads_per_day, 86400).check("uploads:" + uid)

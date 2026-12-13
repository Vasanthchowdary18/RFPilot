"""Redis connection lifecycle.

redis.asyncio.from_url returns a connection pool. decode_responses=True means
all values come back as str, which fits our token-storage use case.
"""

from typing import Any

import redis.asyncio as aioredis

from app.config import settings

_redis: Any = None


async def connect() -> None:
    global _redis
    _redis = aioredis.from_url(settings.redis_url, decode_responses=True)  # type: ignore[no-untyped-call]


async def disconnect() -> None:
    if _redis is not None:
        await _redis.aclose()


def get_redis() -> Any:
    if _redis is None:
        raise RuntimeError("Redis client is not initialised. Call connect() first.")
    return _redis

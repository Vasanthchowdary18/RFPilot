"""Redis connection lifecycle.

redis.asyncio.from_url returns a connection pool. decode_responses=True means
all values come back as str, which fits our token-storage use case.

Upstash uses TLS (rediss://). aioredis.from_url handles the scheme natively.
ARQ's RedisSettings.from_dsn may not parse rediss:// correctly on all versions,
so get_arq_redis_settings() builds the settings object manually for TLS URLs.
"""

from typing import Any
from urllib.parse import urlparse

import arq.connections
import redis.asyncio as aioredis

from app.config import settings

_redis: Any = None


async def connect() -> None:
    global _redis
    # aioredis.from_url handles both redis:// and rediss:// (TLS) natively.
    _redis = aioredis.from_url(settings.redis_url, decode_responses=True)  # type: ignore[no-untyped-call]


async def disconnect() -> None:
    if _redis is not None:
        await _redis.aclose()


def get_redis() -> Any:
    if _redis is None:
        raise RuntimeError("Redis client is not initialised. Call connect() first.")
    return _redis


def get_arq_redis_settings() -> arq.connections.RedisSettings:
    """Build ARQ RedisSettings, handling Upstash TLS (rediss://) connections.

    arq.connections.RedisSettings.from_dsn may silently ignore the ssl=True
    requirement for rediss:// on older arq versions, so we parse manually.
    """
    url = settings.redis_url
    if url.startswith("rediss://"):
        parsed = urlparse(url)
        return arq.connections.RedisSettings(
            host=parsed.hostname or "localhost",
            port=parsed.port or 6380,
            password=parsed.password or None,
            ssl=True,
        )
    return arq.connections.RedisSettings.from_dsn(url)

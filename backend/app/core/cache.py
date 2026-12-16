"""Redis response cache for the /ask endpoint.

Caches the full JSON-serialisable response dict keyed by a SHA-256 hash of
(user_id, doc_id, question).  TTL is 1 hour — long enough to avoid re-hitting
the LLM for the same question during a work session, short enough to pick up
any re-ingestion changes.

Why cache /ask?
  Each ask call runs vector search, BM25, rerank, and optionally a query-
  rewrite LLM call.  Caching prevents burning the free-tier LLM quota when a
  user asks the same question multiple times (e.g. the frontend polling).
"""

import hashlib
import json
from typing import Any

from app.db.redis import get_redis

_CACHE_TTL_SECONDS = 3600  # 1 hour


def ask_cache_key(user_id: str, doc_id: str, question: str) -> str:
    """Deterministic cache key for an ask request."""
    raw = f"{user_id}:{doc_id}:{question.strip().lower()}"
    digest = hashlib.sha256(raw.encode()).hexdigest()[:24]
    return f"ask_cache:{digest}"


async def get_cached_ask(key: str) -> dict[str, Any] | None:
    """Return cached response dict, or None on miss."""
    redis = get_redis()
    data: str | None = await redis.get(key)
    if data is None:
        return None
    return json.loads(data)  # type: ignore[no-any-return]


async def set_cached_ask(key: str, value: dict[str, Any]) -> None:
    """Store response dict in cache with TTL."""
    redis = get_redis()
    await redis.set(key, json.dumps(value), ex=_CACHE_TTL_SECONDS)

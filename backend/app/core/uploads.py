"""Serialize each account's storage check and insert across API processes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.config import settings
from app.core.errors import AppError
from app.db.mongo import get_db
from app.db.redis import get_redis


@asynccontextmanager
async def storage_slot(uid: str, incoming: int) -> AsyncIterator[None]:
    db = get_db()
    limit = settings.storage_limit_mb * 1024 * 1024
    lock = get_redis().lock(f"storage:{uid}", timeout=120, blocking_timeout=5)
    if not await lock.acquire():
        raise AppError("UPLOAD_BUSY", "Another upload is in progress. Try again shortly.", 429)
    try:
        used = 0
        for collection, owner, size in (
            ("pdfs.files", "metadata.user_id", "$length"),
            ("library", "user_id", {"$bsonSize": "$$ROOT"}),
        ):
            rows = (
                await db[collection]
                .aggregate(
                    [
                        {"$match": {owner: uid}},
                        {"$group": {"_id": None, "total": {"$sum": size}}},
                    ]
                )
                .to_list(length=1)
            )
            if rows:
                used += rows[0]["total"]
        if used + incoming > limit:
            raise AppError("STORAGE_LIMIT", "Account document storage limit reached.", 413)
        yield
    finally:
        await lock.release()

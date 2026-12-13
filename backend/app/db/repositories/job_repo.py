"""Job repository — tracks background ingestion jobs.

A job document looks like:
{
    "_id": ObjectId,
    "user_id": str,
    "doc_id": str,          # GridFS file _id as str
    "status": "queued" | "running" | "done" | "failed",
    "error": str | None,
    "chunk_count": int | None,
    "created_at": datetime,
    "updated_at": datetime,
}
"""

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.document import JobStatus


class JobRepository:
    def __init__(self, db: AsyncIOMotorDatabase) -> None:  # type: ignore[type-arg]
        self._col = db["jobs"]

    async def create(self, user_id: str, doc_id: str) -> str:
        """Insert a new queued job and return its string _id."""
        now = datetime.now(tz=timezone.utc)
        result = await self._col.insert_one(
            {
                "user_id": user_id,
                "doc_id": doc_id,
                "status": JobStatus.queued,
                "error": None,
                "chunk_count": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        return str(result.inserted_id)

    async def find_by_id(self, job_id: str) -> dict[str, Any] | None:
        try:
            oid = ObjectId(job_id)
        except Exception:
            return None
        return await self._col.find_one({"_id": oid})

    async def set_running(self, job_id: str) -> None:
        await self._update(job_id, {"status": JobStatus.running})

    async def set_done(self, job_id: str, chunk_count: int) -> None:
        await self._update(job_id, {"status": JobStatus.done, "chunk_count": chunk_count})

    async def set_failed(self, job_id: str, error: str) -> None:
        await self._update(job_id, {"status": JobStatus.failed, "error": error})

    async def _update(self, job_id: str, fields: dict[str, Any]) -> None:
        fields["updated_at"] = datetime.now(tz=timezone.utc)
        await self._col.update_one(
            {"_id": ObjectId(job_id)},
            {"$set": fields},
        )

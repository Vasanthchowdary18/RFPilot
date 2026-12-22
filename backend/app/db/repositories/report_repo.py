"""Repository for the reports collection.

One document per generated report. Status lifecycle:
  queued → running → pending_review → approved
                  ↘ failed
"""

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase


class ReportRepository:
    def __init__(self, db: AsyncIOMotorDatabase) -> None:  # type: ignore[type-arg]
        self._col = db["reports"]

    async def create(self, doc_id: str, user_id: str) -> str:
        """Insert a new report record with status 'queued'. Returns report_id."""
        now = datetime.now(timezone.utc)
        result = await self._col.insert_one(
            {
                "doc_id": doc_id,
                "user_id": user_id,
                "status": "queued",
                "report_md": "",
                "eligibility_section": "",
                "technical_section": "",
                "dates_section": "",
                "risk_section": "",
                "citations": [],
                "critic_iterations": 0,
                "error": "",
                "created_at": now,
                "updated_at": now,
            }
        )
        return str(result.inserted_id)

    async def find(self, report_id: str, user_id: str) -> dict[str, Any] | None:
        """Fetch a report by ID, enforcing user ownership."""
        return await self._col.find_one({"_id": ObjectId(report_id), "user_id": user_id})

    async def queue_retry(self, report_id: str, user_id: str) -> dict[str, Any] | None:
        previous: dict[str, Any] | None = await self._col.find_one_and_update(
            {"_id": ObjectId(report_id), "user_id": user_id, "status": "failed"},
            {"$set": {"status": "queued", "error": ""}},
        )

        return previous

    async def checkpoint(
        self, report_id: str, user_id: str, stage: str, state: dict[str, Any]
    ) -> None:
        await self._col.update_one(
            {"_id": ObjectId(report_id), "user_id": user_id, "status": "running"},
            {
                "$set": {
                    "checkpoint": {"next": stage, "state": state},
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )

    async def set_running(self, report_id: str) -> None:
        await self._col.update_one(
            {"_id": ObjectId(report_id)},
            {"$set": {"status": "running", "updated_at": datetime.now(timezone.utc)}},
        )

    async def set_done(
        self,
        report_id: str,
        report_md: str,
        eligibility_section: str,
        technical_section: str,
        dates_section: str,
        risk_section: str,
        citations: list[str],
        critic_iterations: int,
    ) -> None:
        await self._col.update_one(
            {"_id": ObjectId(report_id)},
            {
                "$unset": {"checkpoint": "", "error": ""},
                "$set": {
                    "status": "pending_review",
                    "report_md": report_md,
                    "eligibility_section": eligibility_section,
                    "technical_section": technical_section,
                    "dates_section": dates_section,
                    "risk_section": risk_section,
                    "citations": citations,
                    "critic_iterations": critic_iterations,
                    "updated_at": datetime.now(timezone.utc),
                },
            },
        )

    async def set_failed(self, report_id: str, error: str) -> None:
        await self._col.update_one(
            {"_id": ObjectId(report_id)},
            {
                "$set": {
                    "status": "failed",
                    "error": error,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )

    async def approve(self, report_id: str, user_id: str) -> bool:
        """Mark report as approved. Returns True if the document was found and updated."""
        result = await self._col.update_one(
            {"_id": ObjectId(report_id), "user_id": user_id, "status": "pending_review"},
            {"$set": {"status": "approved", "updated_at": datetime.now(timezone.utc)}},
        )
        return result.matched_count == 1

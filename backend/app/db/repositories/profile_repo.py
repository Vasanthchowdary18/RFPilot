"""Company profile repository.

Uses upsert so the route handler doesn't need to know whether this is a
first save or an update — it just calls upsert() every time.
"""

from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase


class ProfileRepository:
    def __init__(self, db: AsyncIOMotorDatabase) -> None:  # type: ignore[type-arg]
        self._col = db["company_profiles"]

    async def upsert(self, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
        """Create or replace the profile document for user_id.

        Returns the full stored document (including user_id).
        """
        doc = {"user_id": user_id, **data}
        await self._col.update_one(
            {"user_id": user_id},
            {"$set": doc},
            upsert=True,
        )
        return doc

    async def find_by_user(self, user_id: str) -> dict[str, Any] | None:
        return await self._col.find_one({"user_id": user_id}, {"_id": 0})

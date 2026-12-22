"""User repository — all Mongo access for the users collection.

Architecture rule: routes and services never query Mongo directly; they go
through a repository.  The repository always works with plain dicts or typed
dicts so the layer above doesn't depend on motor internals.
"""

import re
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase


class UserRepository:
    def __init__(self, db: AsyncIOMotorDatabase) -> None:  # type: ignore[type-arg]
        self._col = db["users"]

    async def find_by_email(self, email: str) -> dict[str, Any] | None:
        exact: dict[str, Any] | None = await self._col.find_one({"email": email})
        if exact:
            return exact
        # Do not silently merge older accounts differing only in case.
        matches = (
            await self._col.find(
                {"email": {"$regex": "^" + re.escape(email) + "$", "$options": "i"}}
            )
            .limit(2)
            .to_list(length=2)
        )
        return matches[0] if len(matches) == 1 else None

    async def find_by_id(self, user_id: str) -> dict[str, Any] | None:
        """Look up by the string representation of the MongoDB ObjectId."""
        try:
            oid = ObjectId(user_id)
        except Exception:
            return None
        return await self._col.find_one({"_id": oid})

    async def create(self, user: dict[str, Any]) -> str:
        """Insert a new user document.  Returns the inserted _id as str."""
        result = await self._col.insert_one(user)
        return str(result.inserted_id)

    async def email_exists(self, email: str) -> bool:
        doc = await self._col.find_one(
            {"email": {"$regex": "^" + re.escape(email) + "$", "$options": "i"}}, {"_id": 1}
        )
        return doc is not None

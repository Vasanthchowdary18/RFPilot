"""Document repository — PDF storage via MongoDB GridFS.

GridFS splits large files into 255 KB chunks and stores them across two
collections: `fs.files` (metadata) and `fs.chunks` (binary data). Motor's
AsyncIOMotorGridFSBucket wraps this transparently.

Why GridFS instead of plain object storage?
  - Zero extra services (no S3, no GCS) — fits the free-tier constraint.
  - Files stay in the same DB as metadata, so there's no sync to manage.
  - Atlas free tier allows up to 512 MB total; 50-200 page PDFs are typically
    1-10 MB each, so we have room for dozens of test documents.
"""

from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase, AsyncIOMotorGridFSBucket


class DocumentRepository:
    def __init__(self, db: AsyncIOMotorDatabase) -> None:  # type: ignore[type-arg]
        self._db = db
        self._bucket = AsyncIOMotorGridFSBucket(db, bucket_name="pdfs")

    async def store(self, filename: str, data: bytes, user_id: str) -> str:
        """Upload PDF bytes into GridFS. Returns the file _id as a string."""
        file_id = await self._bucket.upload_from_stream(
            filename,
            data,
            metadata={"user_id": user_id, "filename": filename},
        )
        return str(file_id)

    async def get_bytes(self, doc_id: str) -> bytes:
        """Download a stored PDF and return its raw bytes."""
        stream = await self._bucket.open_download_stream(ObjectId(doc_id))
        return bytes(await stream.read())

    async def get_metadata(self, doc_id: str) -> dict[str, Any] | None:
        """Return the GridFS file document (metadata only, no binary data)."""
        cursor = self._bucket.find({"_id": ObjectId(doc_id)})
        docs = await cursor.to_list(length=1)
        return docs[0] if docs else None

    async def belongs_to_user(self, doc_id: str, user_id: str) -> bool:
        meta = await self.get_metadata(doc_id)
        if meta is None:
            return False
        return bool(meta.get("metadata", {}).get("user_id") == user_id)

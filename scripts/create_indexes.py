"""Create MongoDB Atlas indexes required for hybrid retrieval.

Run once against a live Atlas cluster (or local atlas-local container):

    cd RFPilot
    python scripts/create_indexes.py

Two indexes are created on the `chunks` collection:

1. **Vector Search index** (`chunks_vector_idx`)
   - Field: `embedding` (384-dim, cosine similarity)
   - Pre-filter fields: `user_id`, `doc_id`, `is_parent`
   - Used by: $vectorSearch aggregation stage

2. **Atlas Search index** (`chunks_text_idx`)
   - Field: `text` (BM25 full-text search)
   - Used by: $search aggregation stage

Why two indexes?
  Vector search finds semantically similar chunks (good for paraphrased queries).
  BM25 finds exact keyword matches (good for acronyms, names, numbers).
  RRF merges both result lists for better coverage than either alone.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

MONGODB_URL = os.environ["MONGODB_URL"]
MONGODB_DB_NAME = os.environ.get("MONGODB_DB_NAME", "rfpilot")

# ── Vector Search index definition ───────────────────────────────────────────
VECTOR_INDEX = {
    "name": "chunks_vector_idx",
    "type": "vectorSearch",
    "definition": {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": 384,
                "similarity": "cosine",
            },
            # Pre-filter fields — must be listed here to use in $vectorSearch filter
            {"type": "filter", "path": "user_id"},
            {"type": "filter", "path": "doc_id"},
            {"type": "filter", "path": "is_parent"},
        ]
    },
}

# ── Atlas Search (BM25) index definition ─────────────────────────────────────
SEARCH_INDEX = {
    "name": "chunks_text_idx",
    "type": "search",
    "definition": {
        "mappings": {
            "dynamic": False,
            "fields": {
                "text": {"type": "string", "analyzer": "lucene.english"},
                "user_id": {"type": "string"},
                "doc_id": {"type": "string"},
                "is_parent": {"type": "boolean"},
            },
        }
    },
}


async def main() -> None:
    client: AsyncIOMotorClient = AsyncIOMotorClient(MONGODB_URL)  # type: ignore[type-arg]
    db = client[MONGODB_DB_NAME]
    col = db["chunks"]

    # Atlas requires the collection to exist before creating search indexes.
    # Insert a placeholder document and delete it immediately if collection is empty.
    if not await col.find_one():
        await col.insert_one({"_init": True})
        await col.delete_one({"_init": True})
        print("Created empty 'chunks' collection on Atlas.")

    # List existing indexes to avoid duplicate creation errors.
    existing = await col.list_search_indexes().to_list(length=50)
    existing_names = {idx["name"] for idx in existing}

    created = []
    skipped = []

    for idx_def in [VECTOR_INDEX, SEARCH_INDEX]:
        name = idx_def["name"]
        if name in existing_names:
            skipped.append(name)
            continue
        await col.create_search_index(idx_def)  # type: ignore[arg-type]
        created.append(name)

    if created:
        print(f"Created indexes: {', '.join(created)}")
        print("Note: Atlas takes 1-3 minutes to build indexes. Wait before querying.")
    if skipped:
        print(f"Already exist (skipped): {', '.join(skipped)}")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())

"""BM25 retrieval — $search against Atlas Search (full-text) index.

Atlas Search uses Apache Lucene under the hood with the BM25 ranking algorithm.
It handles stemming, stop-word removal, and fuzzy matching out of the box.

Why BM25 alongside vector search?
  Vector search is great for semantic similarity but misses exact keywords:
  an RFP that says "ISO/IEC 27001:2013" may not match "ISO 27001" by cosine
  similarity alone. BM25 catches exact and near-exact term matches.

Returns a list of dicts with chunk fields + `bm25_score` (Lucene score).
"""

from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase


async def bm25_search(
    db: AsyncIOMotorDatabase,  # type: ignore[type-arg]
    query: str,
    doc_id: str,
    user_id: str,
    top_k: int = 20,
) -> list[dict[str, Any]]:
    """Run Atlas Search (BM25) against the chunks collection."""
    pipeline = [
        {
            "$search": {
                "index": "chunks_text_idx",
                "compound": {
                    "must": [
                        {
                            "text": {
                                "query": query,
                                "path": "text",
                                "fuzzy": {"maxEdits": 1},  # tolerate 1-char typos
                            }
                        }
                    ],
                    "filter": [
                        {"equals": {"path": "user_id", "value": user_id}},
                        {"equals": {"path": "doc_id", "value": doc_id}},
                        {"equals": {"path": "is_parent", "value": False}},
                    ],
                },
            }
        },
        {"$limit": top_k},
        {"$addFields": {"bm25_score": {"$meta": "searchScore"}}},
    ]

    cursor = db["chunks"].aggregate(pipeline)  # type: ignore[arg-type]
    return await cursor.to_list(length=top_k)

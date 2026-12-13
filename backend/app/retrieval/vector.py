"""Vector retrieval — $vectorSearch against Atlas Vector Search index.

$vectorSearch is an Atlas-only aggregation stage that does approximate nearest
neighbour (ANN) search using HNSW. It pre-filters on `user_id`, `doc_id`, and
`is_parent=False` so we only search child chunks (which carry the embeddings).

Why only child chunks?
  Parent chunks are stored for context expansion but not embedded — their
  vectors would be noisy averages of longer text. We embed and search only
  the small, focused child chunks (128 tokens).

Returns a list of dicts with chunk fields + `vector_score` (cosine similarity).
"""

from typing import Any

from fastembed import TextEmbedding
from motor.motor_asyncio import AsyncIOMotorDatabase

_embedder: TextEmbedding | None = None


def _get_embedder() -> TextEmbedding:
    global _embedder
    if _embedder is None:
        _embedder = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
    return _embedder


# Number of candidates Atlas examines before returning top-k results.
# Higher = more accurate but slower. 150 is a good balance for small collections.
_NUM_CANDIDATES = 150


async def vector_search(
    db: AsyncIOMotorDatabase,  # type: ignore[type-arg]
    query: str,
    doc_id: str,
    user_id: str,
    top_k: int = 20,
) -> list[dict[str, Any]]:
    """Embed the query and run $vectorSearch, returning top_k child chunks."""
    # fastembed is synchronous — run in thread to avoid blocking the event loop.
    import asyncio

    loop = asyncio.get_event_loop()
    query_vector: list[float] = await loop.run_in_executor(
        None, lambda: list(_get_embedder().embed([query]))[0].tolist()
    )

    pipeline = [
        {
            "$vectorSearch": {
                "index": "chunks_vector_idx",
                "path": "embedding",
                "queryVector": query_vector,
                "numCandidates": _NUM_CANDIDATES,
                "limit": top_k,
                "filter": {
                    "user_id": {"$eq": user_id},
                    "doc_id": {"$eq": doc_id},
                    "is_parent": {"$eq": False},
                },
            }
        },
        {
            "$addFields": {
                "vector_score": {"$meta": "vectorSearchScore"},
            }
        },
    ]

    cursor = db["chunks"].aggregate(pipeline)  # type: ignore[arg-type]
    return await cursor.to_list(length=top_k)

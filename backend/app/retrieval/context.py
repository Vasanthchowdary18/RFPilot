"""Parent chunk expansion — swap child chunks for their parent chunks.

Why expand to parents?
  Child chunks (128 tokens) are small enough for precise vector search but
  too short for an LLM to generate a well-grounded answer. Each child has a
  `parent_id` pointing to its parent chunk (~512 tokens). We fetch the parents
  so the LLM gets broader context while the search benefited from child precision.

  This is the "small-to-big retrieval" pattern.

Input: list of child chunk dicts (from reranker).
Output: list of parent chunk dicts (deduplicated by parent_id).
"""

from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase


async def expand_to_parents(
    db: AsyncIOMotorDatabase,  # type: ignore[type-arg]
    child_chunks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fetch the parent chunk for each child. Deduplicates by parent_id."""
    if not child_chunks:
        return []

    # Collect unique parent_ids preserving order of first appearance.
    seen: set[str] = set()
    parent_ids: list[str] = []
    for chunk in child_chunks:
        pid = chunk.get("parent_id")
        if pid and pid not in seen:
            seen.add(pid)
            parent_ids.append(pid)

    if not parent_ids:
        # Chunks have no parent_id — return as-is (shouldn't happen in normal flow).
        return child_chunks

    cursor = db["chunks"].find(
        {
            "chunk_id": {"$in": parent_ids},
            "is_parent": True,
            "user_id": child_chunks[0]["user_id"],
            "doc_id": child_chunks[0]["doc_id"],
        }
    )
    parents_raw = await cursor.to_list(length=len(parent_ids))

    # Re-order parents to match the order of parent_ids (preserves rerank order).
    parents_by_id = {p["chunk_id"]: p for p in parents_raw}
    return [parents_by_id[pid] for pid in parent_ids if pid in parents_by_id]

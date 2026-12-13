"""Retrieval pipeline helper for agent nodes.

Wraps the full hybrid retrieval pipeline (vector + BM25 → RRF → rerank →
parent expand) in a single async call so agent nodes don't repeat the same
boilerplate.
"""

import asyncio
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.retrieval.bm25 import bm25_search
from app.retrieval.context import expand_to_parents
from app.retrieval.query_rewriter import rewrite_query
from app.retrieval.reranker import rerank
from app.retrieval.rrf import reciprocal_rank_fusion
from app.retrieval.vector import vector_search


async def retrieve_chunks(
    db: AsyncIOMotorDatabase,  # type: ignore[type-arg]
    query: str,
    doc_id: str,
    user_id: str,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Full hybrid retrieval: query rewrite → vector+BM25 → RRF → rerank → parent expand.

    Returns up to `top_k` parent chunks, each with chunk_id, text,
    section_heading, page_start, page_end.
    """
    rewritten = await rewrite_query(query)

    vector_results, bm25_results = await asyncio.gather(
        vector_search(db, rewritten, doc_id, user_id, top_k=20),
        bm25_search(db, rewritten, doc_id, user_id, top_k=20),
    )

    fused = reciprocal_rank_fusion(vector_results, bm25_results, top_k=20)
    reranked = await rerank(rewritten, fused, top_k=top_k)
    parents = await expand_to_parents(db, reranked)
    return parents

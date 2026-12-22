"""Ask endpoint — retrieves relevant chunks from an ingested RFP.

POST /api/v1/ask

Full pipeline:
  1. Guardrails (length, injection check)
  2. Rate limit (20 calls / min per user)
  3. Cache hit? → return cached response
  4. Rewrite query (LLM)
  5. Vector search + BM25 in parallel (top 20 each)
  6. RRF fusion → top 20
  7. Cross-encoder rerank → top 5
  8. Parent chunk expansion (small-to-big)
  9. Cache result, return response

Week 5 additions: guardrails, rate limit, Redis response cache.
"""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_user
from app.core.cache import ask_cache_key, get_cached_ask, set_cached_ask
from app.core.errors import AppError, NotFoundError
from app.core.rate_limit import ASK_LIMITER
from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
from app.llm.guardrails import validate_question
from app.retrieval.bm25 import bm25_search
from app.retrieval.context import expand_to_parents
from app.retrieval.query_rewriter import rewrite_query
from app.retrieval.reranker import rerank
from app.retrieval.rrf import reciprocal_rank_fusion
from app.retrieval.vector import vector_search
from app.schemas.ask import AskRequest, AskResponse, ChunkResult

router = APIRouter(prefix="/ask")


@router.post("", response_model=AskResponse)
async def ask(
    body: AskRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> AskResponse:
    """Run hybrid retrieval on an ingested RFP and return ranked context."""
    user_id = str(current_user["_id"])

    # ── Guardrails ────────────────────────────────────────────────────────────
    validate_question(body.question)

    # ── Rate limit ────────────────────────────────────────────────────────────
    await ASK_LIMITER.check(user_id)

    db = get_db()

    # Verify the document belongs to this user.
    doc_repo = DocumentRepository(db)
    if not await doc_repo.belongs_to_user(body.doc_id, user_id):
        raise NotFoundError("Document")

    # Verify the document has been ingested (chunks exist).
    chunk_count = await db["chunks"].count_documents(
        {"doc_id": body.doc_id, "user_id": user_id, "is_parent": False}
    )
    if chunk_count == 0:
        raise AppError(
            "NOT_INGESTED",
            "Document has not been ingested yet. Wait for the job to complete.",
            status_code=409,
        )

    # ── Cache lookup ──────────────────────────────────────────────────────────
    cache_key = ask_cache_key(user_id, body.doc_id, body.question)
    cached = await get_cached_ask(cache_key)
    if cached is not None:
        return AskResponse(**cached)

    # ── 1. Rewrite query ──────────────────────────────────────────────────────
    rewritten = await rewrite_query(body.question)

    # ── 2 & 3. Retrieve from both indexes in parallel ─────────────────────────
    vector_results, bm25_results = await asyncio.gather(
        vector_search(db, rewritten, body.doc_id, user_id, top_k=20),
        bm25_search(db, rewritten, body.doc_id, user_id, top_k=20),
    )

    # ── 4. RRF fusion ─────────────────────────────────────────────────────────
    fused = reciprocal_rank_fusion(vector_results, bm25_results, top_k=20)

    # ── 5. Rerank ─────────────────────────────────────────────────────────────
    reranked = await rerank(rewritten, fused, top_k=5)

    # ── 6. Expand to parent chunks ────────────────────────────────────────────
    parents = await expand_to_parents(db, reranked)

    # ── 7. Build response ─────────────────────────────────────────────────────
    # Use reranked scores (from child) on the parent for citation.
    score_map: dict[str, float] = {}
    for child in reranked:
        # Reranked children are best first. Preserve each parent's highest score.
        score_map.setdefault(
            child.get("parent_id") or child["chunk_id"],
            child.get("rerank_score", child.get("rrf_score", 0.0)),
        )

    chunks_out = [
        ChunkResult(
            chunk_id=p["chunk_id"],
            text=p["text"],
            section_heading=p.get("section_heading", ""),
            page_start=p.get("page_start", 0),
            page_end=p.get("page_end", 0),
            rerank_score=score_map.get(p["chunk_id"], 0.0),
        )
        for p in parents
    ]

    response = AskResponse(
        doc_id=body.doc_id,
        question=body.question,
        rewritten_query=rewritten,
        chunks=chunks_out,
    )

    # ── 8. Cache result ───────────────────────────────────────────────────────
    await set_cached_ask(cache_key, response.model_dump())

    return response

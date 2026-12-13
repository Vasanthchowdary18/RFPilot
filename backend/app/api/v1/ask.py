"""Ask endpoint — retrieves relevant chunks from an ingested RFP.

POST /api/v1/ask

Full pipeline:
  1. Rewrite query (Groq LLM) for better retrieval
  2. Vector search (Atlas $vectorSearch, top 20)
  3. BM25 search (Atlas $search, top 20)
  4. RRF fusion → top 20 merged
  5. Cross-encoder rerank → top 5
  6. Parent chunk expansion (small-to-big)
  7. Return ranked context chunks with citation metadata

This endpoint is the core of RFPilot — agents in Week 4+ will call it
to gather evidence before generating bid analysis sections.
"""

from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_user
from app.core.errors import AppError, NotFoundError
from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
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

    # ── 1. Rewrite query ──────────────────────────────────────────────────────
    rewritten = await rewrite_query(body.question)

    # ── 2 & 3. Retrieve from both indexes in parallel ─────────────────────────
    import asyncio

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
    score_map = {c.get("parent_id", c["chunk_id"]): c.get("rerank_score", 0.0) for c in reranked}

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

    return AskResponse(
        doc_id=body.doc_id,
        question=body.question,
        rewritten_query=rewritten,
        chunks=chunks_out,
    )

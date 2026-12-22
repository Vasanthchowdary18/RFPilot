"""Cross-encoder reranker — scores query-chunk pairs for final ranking.

Why rerank after RRF?
  RRF merges rankings but doesn't re-score with the actual query text.
  A cross-encoder reads (query, chunk) together and produces a relevance
  score — it's more accurate than bi-encoder cosine similarity but too
  slow to run on thousands of chunks. We run it only on the ~20 RRF results.

fastembed ships a cross-encoder (BAAI/bge-reranker-base) that runs on CPU.
It's synchronous (C extension), so we run it in a threadpool.
"""

import asyncio
import threading
from typing import Any

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.config import settings

_reranker: TextCrossEncoder | None = None
_score_lock = threading.Lock()


def get_reranker() -> TextCrossEncoder:
    """Lazy-load the cross-encoder model (cached after first call)."""
    global _reranker
    if _reranker is None:
        _reranker = TextCrossEncoder(model_name="Xenova/ms-marco-MiniLM-L-6-v2")
    return _reranker


async def rerank(
    query: str,
    chunks: list[dict[str, Any]],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Rerank chunks using the cross-encoder, return top_k.

    Runs the CPU-bound model in a thread to avoid blocking the event loop.
    """
    if not chunks:
        return []

    if not settings.enable_reranker:
        # Inputs are already ordered by reciprocal rank fusion.
        return chunks[:top_k]

    texts = [c["text"] for c in chunks]

    loop = asyncio.get_event_loop()

    def _score() -> list[float]:
        # The four specialists share one model. Bound simultaneous ONNX buffers.
        with _score_lock:
            return list(get_reranker().rerank(query, texts, batch_size=2))

    scores = await loop.run_in_executor(None, _score)

    # Attach scores and sort.
    scored = [(score, chunk) for score, chunk in zip(scores, chunks, strict=False)]
    scored.sort(key=lambda x: x[0], reverse=True)

    result = []
    for score, chunk in scored[:top_k]:
        c = chunk.copy()
        c["rerank_score"] = float(score)
        result.append(c)
    return result

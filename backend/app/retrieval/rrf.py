"""Reciprocal Rank Fusion (RRF) — merges ranked lists from multiple retrievers.

RRF formula for a document d across ranked lists:
    RRF(d) = Σ  1 / (k + rank_i(d))

where k=60 is a smoothing constant (standard choice from the original paper).

Why RRF instead of score normalization?
  Vector scores (cosine) and BM25 scores (Lucene) live on completely different
  scales. Normalizing them requires knowing the min/max across the whole
  collection. RRF only uses ranks — it's scale-free and empirically hard to
  beat on hybrid retrieval benchmarks.

Input: two lists of chunk dicts (vector results, BM25 results), each already
       ranked best-first.
Output: a single merged list, deduplicated by chunk_id, ranked by RRF score.
"""

from typing import Any

_K = 60  # RRF smoothing constant


def reciprocal_rank_fusion(
    *ranked_lists: list[dict[str, Any]],
    top_k: int = 20,
) -> list[dict[str, Any]]:
    """Merge ranked lists using RRF. Returns top_k unique chunks."""
    scores: dict[str, float] = {}
    chunks: dict[str, dict[str, Any]] = {}

    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            cid = chunk["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (_K + rank)
            chunks[cid] = chunk  # keep the chunk dict for later retrieval

    # Sort by RRF score descending, return top_k.
    sorted_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    result = []
    for cid in sorted_ids[:top_k]:
        chunk = chunks[cid].copy()
        chunk["rrf_score"] = scores[cid]
        result.append(chunk)
    return result

"""Unit tests for Reciprocal Rank Fusion."""

from app.retrieval.rrf import reciprocal_rank_fusion


def _chunk(chunk_id: str, text: str = "text") -> dict:
    return {"chunk_id": chunk_id, "text": text}


def test_rrf_merges_two_lists() -> None:
    vec = [_chunk("a"), _chunk("b"), _chunk("c")]
    bm25 = [_chunk("b"), _chunk("d"), _chunk("a")]
    result = reciprocal_rank_fusion(vec, bm25, top_k=4)
    ids = [r["chunk_id"] for r in result]
    # "b" appears in both lists at rank 2 and 1 → highest RRF score
    assert ids[0] == "b"
    assert set(ids) == {"a", "b", "c", "d"}


def test_rrf_deduplicates() -> None:
    vec = [_chunk("x"), _chunk("y")]
    bm25 = [_chunk("x"), _chunk("z")]
    result = reciprocal_rank_fusion(vec, bm25, top_k=10)
    ids = [r["chunk_id"] for r in result]
    assert ids.count("x") == 1


def test_rrf_attaches_score() -> None:
    vec = [_chunk("a")]
    result = reciprocal_rank_fusion(vec, top_k=1)
    assert "rrf_score" in result[0]
    assert result[0]["rrf_score"] > 0


def test_rrf_top_k_limits_output() -> None:
    vec = [_chunk(str(i)) for i in range(10)]
    result = reciprocal_rank_fusion(vec, top_k=3)
    assert len(result) == 3


def test_rrf_empty_lists() -> None:
    result = reciprocal_rank_fusion([], [], top_k=5)
    assert result == []

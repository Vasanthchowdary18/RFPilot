from unittest.mock import Mock, patch

import pytest

from app.ingestion.chunker import Chunk
from app.ingestion.embedder import embed_chunks, embed_query
from app.retrieval.reranker import rerank


def test_shared_embedding_model() -> None:
    with (
        patch("app.ingestion.embedder._embedding_model", None),
        patch("app.ingestion.embedder.TextEmbedding") as factory,
    ):
        vector = Mock()
        vector.tolist.return_value = [1.0]
        factory.return_value.embed.side_effect = [[vector], [[2.0]]]
        embed_chunks([Chunk("1", "doc", "user", "Title", 1, 1, 1, "text", False)])
        assert embed_query("query") == [2.0]
        factory.assert_called_once()


def test_embedding_batches_preserve_child_order() -> None:
    chunks = [Chunk(str(i), "doc", "user", "Title", 1, 1, 1, str(i), i == 0) for i in range(12)]
    vectors = [Mock() for _ in chunks[1:]]
    for i, vector in enumerate(vectors):
        vector.tolist.return_value = [float(i)]
    with patch("app.ingestion.embedder._get_model") as model:
        model.return_value.embed.return_value = iter(vectors)
        embed_chunks(chunks)
        model.return_value.embed.assert_called_once_with(
            [chunk.text for chunk in chunks[1:]], batch_size=2
        )
    assert chunks[0].embedding == []
    assert [chunk.embedding for chunk in chunks[1:]] == [[float(i)] for i in range(11)]


@pytest.mark.asyncio
async def test_top_results_span_reranking_batches() -> None:
    texts = ["first", "second", "third", "fourth"]
    with patch("app.retrieval.reranker.get_reranker") as model:
        model.return_value.rerank.return_value = iter([0.1, 0.8, 0.9, 0.2])
        result = await rerank("query", [{"text": text} for text in texts], top_k=2)
        model.return_value.rerank.assert_called_once_with("query", texts, batch_size=2)
    assert [row["text"] for row in result] == ["third", "second"]


@pytest.mark.asyncio
async def test_free_host_keeps_fusion_order_without_loading_model() -> None:
    chunks = [{"text": "first", "rrf_score": 0.03}, {"text": "second", "rrf_score": 0.02}]
    with (
        patch("app.retrieval.reranker.settings.enable_reranker", False),
        patch("app.retrieval.reranker.get_reranker") as model,
    ):
        assert await rerank("query", chunks, top_k=1) == chunks[:1]
        model.assert_not_called()

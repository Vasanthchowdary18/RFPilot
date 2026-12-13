"""Embedder — generates vectors for child chunks using fastembed.

Model: BAAI/bge-small-en-v1.5
  - 384 dimensions
  - Runs entirely on CPU (no GPU needed)
  - ~130 MB model download on first use (cached at ~/.cache/fastembed)
  - Free, no API key

Why only embed child chunks?
  Parent chunks are retrieved by ID after a child chunk matches. Embedding the
  large parent would dilute the signal — small precise chunks find better
  nearest neighbours.

fastembed is synchronous, so we run it in a threadpool.
"""

from __future__ import annotations

from fastembed import TextEmbedding

from app.ingestion.chunker import Chunk

_MODEL_NAME = "BAAI/bge-small-en-v1.5"
_embedding_model: TextEmbedding | None = None


def _get_model() -> TextEmbedding:
    """Lazy-load the model once per process (cached after first call)."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = TextEmbedding(model_name=_MODEL_NAME)
    return _embedding_model


def embed_chunks(chunks: list[Chunk]) -> list[Chunk]:
    """Add `.embedding` to every child chunk. Runs synchronously — use threadpool.

    Parent chunks are skipped (they are fetched by ID, not by similarity).
    """
    model = _get_model()
    children = [c for c in chunks if not c.is_parent]

    if not children:
        return chunks

    texts = [c.text for c in children]
    # fastembed returns a generator of numpy arrays.
    vectors = list(model.embed(texts))

    child_iter = iter(children)
    for vec in vectors:
        child = next(child_iter)
        child.embedding = vec.tolist()

    return chunks

"""Parent-child chunker.

Why parent-child chunking?
  Small chunks (128 tokens) are embedded and searched — small vectors have
  better precision. But a 128-token snippet is often too short to give an LLM
  enough context to answer well. So we store a larger parent chunk (512 tokens)
  and return it at retrieval time, using the child only for the similarity search.

  This is sometimes called "small-to-big retrieval" or "sentence window retrieval".

Each chunk carries:
  - chunk_id: deterministic "{doc_id}-{section_idx}-{chunk_idx}"
  - doc_id, user_id: for pre-filtering in vector search
  - section_heading, section_level: citation context
  - page_start, page_end: citation context
  - text: the chunk text
  - parent_id: child chunks point to their parent; parent chunks have parent_id=None
  - is_parent: True for the large context chunk
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.ingestion.sectioner import Section

PARENT_TOKEN_TARGET = 512
CHILD_TOKEN_TARGET = 128

# Rough approximation: 1 token ≈ 4 characters (good enough for splitting).
_CHARS_PER_TOKEN = 4
PARENT_CHAR_TARGET = PARENT_TOKEN_TARGET * _CHARS_PER_TOKEN  # ~2048
CHILD_CHAR_TARGET = CHILD_TOKEN_TARGET * _CHARS_PER_TOKEN  # ~512


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    user_id: str
    section_heading: str
    section_level: int
    page_start: int
    page_end: int
    text: str
    is_parent: bool
    parent_id: str | None = None
    embedding: list[float] = field(default_factory=list)


def _split_text(text: str, max_chars: int) -> list[str]:
    """Split text into pieces of at most max_chars, breaking on sentence boundaries."""
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    # Split on sentence-ending punctuation followed by whitespace.
    import re

    sentences = re.split(r"(?<=[.!?])\s+", text)
    current = ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 <= max_chars:
            current = (current + " " + sentence).strip()
        else:
            if current:
                pieces.append(current)
            # If a single sentence is longer than max_chars, hard-split it.
            while len(sentence) > max_chars:
                pieces.append(sentence[:max_chars])
                sentence = sentence[max_chars:]
            current = sentence
    if current:
        pieces.append(current)
    return pieces


def chunk_sections(
    sections: list[Section],
    doc_id: str,
    user_id: str,
) -> list[Chunk]:
    """Convert sections into parent + child chunks."""
    chunks: list[Chunk] = []

    for s_idx, section in enumerate(sections):
        if not section.text.strip():
            continue

        # ── Parent chunks ─────────────────────────────────────────────────────
        parent_pieces = _split_text(section.text, PARENT_CHAR_TARGET)

        for p_idx, parent_text in enumerate(parent_pieces):
            parent_id = f"{doc_id}-{s_idx}-p{p_idx}"
            parent = Chunk(
                chunk_id=parent_id,
                doc_id=doc_id,
                user_id=user_id,
                section_heading=section.heading,
                section_level=section.level,
                page_start=section.page_start,
                page_end=section.page_end,
                text=parent_text,
                is_parent=True,
                parent_id=None,
            )
            chunks.append(parent)

            # ── Child chunks (embedded, searched) ────────────────────────────
            child_pieces = _split_text(parent_text, CHILD_CHAR_TARGET)
            for c_idx, child_text in enumerate(child_pieces):
                child = Chunk(
                    chunk_id=f"{parent_id}-c{c_idx}",
                    doc_id=doc_id,
                    user_id=user_id,
                    section_heading=section.heading,
                    section_level=section.level,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    text=child_text,
                    is_parent=False,
                    parent_id=parent_id,
                )
                chunks.append(child)

    return chunks

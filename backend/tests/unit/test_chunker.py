"""Unit tests for the chunker — no DB, no network, no embeddings."""

from app.ingestion.chunker import CHILD_CHAR_TARGET, chunk_sections
from app.ingestion.sectioner import Section


def _make_section(text: str, heading: str = "1. Test Section") -> Section:
    return Section(heading=heading, level=1, text=text, page_start=1, page_end=1)


def test_short_section_produces_one_parent_one_child() -> None:
    section = _make_section("This is a short section with a single sentence.")
    chunks = chunk_sections([section], doc_id="doc1", user_id="u1")
    parents = [c for c in chunks if c.is_parent]
    children = [c for c in chunks if not c.is_parent]
    assert len(parents) == 1
    assert len(children) == 1
    assert children[0].parent_id == parents[0].chunk_id


def test_child_text_fits_within_target() -> None:
    # Generate a text long enough to produce multiple child chunks.
    long_text = ("This is a sentence. " * 200).strip()
    section = _make_section(long_text)
    chunks = chunk_sections([section], doc_id="doc1", user_id="u1")
    children = [c for c in chunks if not c.is_parent]
    for child in children:
        assert len(child.text) <= CHILD_CHAR_TARGET + 50  # small tolerance


def test_chunk_ids_are_unique() -> None:
    sections = [
        _make_section("First section text. " * 10, heading="1. First"),
        _make_section("Second section text. " * 10, heading="2. Second"),
    ]
    chunks = chunk_sections(sections, doc_id="doc1", user_id="u1")
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids)), "Chunk IDs must be unique"


def test_all_chunks_carry_doc_and_user_ids() -> None:
    section = _make_section("Some content here.")
    chunks = chunk_sections([section], doc_id="mydoc", user_id="myuser")
    for chunk in chunks:
        assert chunk.doc_id == "mydoc"
        assert chunk.user_id == "myuser"


def test_empty_section_produces_no_chunks() -> None:
    section = _make_section("   \n  ")
    chunks = chunk_sections([section], doc_id="doc1", user_id="u1")
    assert chunks == []


def test_section_metadata_propagates_to_chunks() -> None:
    section = Section(
        heading="2.3 Technical Requirements",
        level=2,
        text="Must support Python 3.10.",
        page_start=5,
        page_end=7,
    )
    chunks = chunk_sections([section], doc_id="doc1", user_id="u1")
    for chunk in chunks:
        assert chunk.section_heading == "2.3 Technical Requirements"
        assert chunk.section_level == 2
        assert chunk.page_start == 5
        assert chunk.page_end == 7

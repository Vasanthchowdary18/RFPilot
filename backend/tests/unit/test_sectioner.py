"""Unit tests for the section detector."""

from app.ingestion.parser import PageText, ParsedDocument
from app.ingestion.sectioner import detect_sections


def _doc(*pages: str) -> ParsedDocument:
    doc = ParsedDocument()
    for i, text in enumerate(pages, start=1):
        doc.pages.append(PageText(page_num=i, text=text))
    return doc


def test_detects_numbered_headings() -> None:
    doc = _doc(
        "1. SCOPE OF WORK\nThe vendor must provide cloud services.\n"
        "2. ELIGIBILITY CRITERIA\nOnly ISO-certified firms may apply."
    )
    sections = detect_sections(doc)
    headings = [s.heading for s in sections]
    assert any("SCOPE" in h for h in headings)
    assert any("ELIGIBILITY" in h for h in headings)


def test_preamble_captured_before_first_heading() -> None:
    doc = _doc("This is the introduction.\n1. SECTION ONE\nContent here.")
    sections = detect_sections(doc)
    # First section should be the preamble (before any heading).
    assert sections[0].heading == "preamble"
    assert "introduction" in sections[0].text


def test_section_text_does_not_include_next_heading() -> None:
    doc = _doc("1. FIRST SECTION\nFirst content.\n2. SECOND SECTION\nSecond content.")
    sections = detect_sections(doc)
    first = next(s for s in sections if "FIRST" in s.heading)
    assert "SECOND SECTION" not in first.text


def test_empty_document_returns_empty_list() -> None:
    doc = _doc("")
    sections = detect_sections(doc)
    # Either empty or one preamble with empty text — both are acceptable.
    non_empty = [s for s in sections if s.text.strip()]
    assert non_empty == []


def test_page_numbers_assigned_correctly() -> None:
    doc = _doc(
        "1. FIRST SECTION\nContent on page 1.",
        "2. SECOND SECTION\nContent on page 2.",
    )
    sections = detect_sections(doc)
    second = next((s for s in sections if "SECOND" in s.heading), None)
    assert second is not None
    assert second.page_start == 2

"""PDF parser — extracts text page by page.

Uses PyMuPDF (fitz) as the primary extractor because it is fast and handles
most PDFs well. pdfplumber is used as a fallback for pages that PyMuPDF
returns very little text for (often scanned / image-heavy pages with tables).

Both libraries are synchronous (C extensions under the hood), so the caller
must run them in a threadpool to avoid blocking the event loop.
"""

import os
from dataclasses import dataclass, field

import pdfplumber
import pymupdf as fitz


@dataclass
class PageText:
    page_num: int  # 1-based
    text: str
    source: str = "pymupdf"  # "pymupdf" | "pdfplumber"


@dataclass
class ParsedDocument:
    pages: list[PageText] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text.strip())

    @property
    def page_count(self) -> int:
        return len(self.pages)


def parse_pdf(data: bytes) -> ParsedDocument:
    """Parse a PDF from raw bytes. Runs synchronously — call via run_in_threadpool.

    Strategy:
      1. Extract all pages with PyMuPDF.
      2. For pages with < 100 characters (likely image-heavy), retry with pdfplumber.
    """
    doc = ParsedDocument()

    # ── PyMuPDF pass ─────────────────────────────────────────────────────────
    with fitz.open(stream=data, filetype="pdf") as pdf:  # type: ignore[no-untyped-call]
        for i, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            doc.pages.append(PageText(page_num=i, text=text, source="pymupdf"))

    # ── pdfplumber fallback for sparse pages ──────────────────────────────────
    sparse = [p for p in doc.pages if len(p.text) < 100]
    if sparse:
        import io

        with pdfplumber.open(io.BytesIO(data)) as pdf_pl:
            for page_obj in doc.pages:
                if len(page_obj.text) < 100:
                    pl_page = pdf_pl.pages[page_obj.page_num - 1]
                    fallback = (pl_page.extract_text() or "").strip()
                    if len(fallback) > len(page_obj.text):
                        page_obj.text = fallback
                        page_obj.source = "pdfplumber"

    tessdata = os.getenv("TESSDATA_PREFIX")
    if sparse and tessdata:
        with fitz.open(stream=data, filetype="pdf") as pdf:  # type: ignore[no-untyped-call]
            for item in sparse:
                if len(item.text) >= 100:
                    continue
                page = pdf[item.page_num - 1]
                ocr = page.get_textpage_ocr(tessdata=tessdata, full=True, dpi=150)
                text = page.get_text(textpage=ocr).strip()
                if len(text) > len(item.text):
                    item.text, item.source = text, "ocr"
    return doc

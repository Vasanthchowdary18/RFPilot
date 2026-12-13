"""Section detector — builds a lightweight section tree from page text.

RFPs follow a predictable structure: numbered headings like
  "1. SCOPE OF WORK", "2.3 Technical Requirements", "SECTION A — Eligibility"

We detect headings with a regex and assign each span of text to a section.
This gives chunks their section context (used later in prompts and citations).

The output is a flat list of Section objects, each with:
  - heading: the detected heading text (or "preamble" for pre-heading content)
  - level: 1 = top-level, 2 = sub-section, 3 = sub-sub-section
  - text: the full text under that heading
  - page_start / page_end: page range (1-based)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.ingestion.parser import ParsedDocument

# Matches numbered headings like "1.", "2.3", "10.1.2" or ALL-CAPS short lines.
_HEADING_RE = re.compile(
    r"^(\d+(?:\.\d+){0,2}\.?\s+[A-Z].{3,80}|[A-Z][A-Z\s\-]{5,60})$",
    re.MULTILINE,
)


@dataclass
class Section:
    heading: str
    level: int  # 1 | 2 | 3
    text: str
    page_start: int
    page_end: int
    children: list[Section] = field(default_factory=list)


def _heading_level(heading: str) -> int:
    """Infer depth from the numbering pattern: '1.' → 1, '1.2' → 2, '1.2.3' → 3."""
    m = re.match(r"^(\d+)(\.(\d+))?(\.(\d+))?", heading)
    if not m:
        return 1
    if m.group(5):
        return 3
    if m.group(3):
        return 2
    return 1


def detect_sections(doc: ParsedDocument) -> list[Section]:
    """Return a flat list of sections detected across the document."""
    sections: list[Section] = []
    current_heading = "preamble"
    current_level = 1
    current_start = 1
    current_lines: list[str] = []

    for page in doc.pages:
        lines = page.text.splitlines()
        for line in lines:
            stripped = line.strip()
            if _HEADING_RE.match(stripped):
                # Save the previous section.
                if current_lines:
                    sections.append(
                        Section(
                            heading=current_heading,
                            level=current_level,
                            text="\n".join(current_lines).strip(),
                            page_start=current_start,
                            page_end=page.page_num,
                        )
                    )
                current_heading = stripped
                current_level = _heading_level(stripped)
                current_start = page.page_num
                current_lines = []
            else:
                current_lines.append(line)

    # Flush last section.
    if current_lines:
        last_page = doc.pages[-1].page_num if doc.pages else 1
        sections.append(
            Section(
                heading=current_heading,
                level=current_level,
                text="\n".join(current_lines).strip(),
                page_start=current_start,
                page_end=last_page,
            )
        )

    return sections

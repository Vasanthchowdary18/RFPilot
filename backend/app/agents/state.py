"""Shared LangGraph state for the RFP report generation graph.

ReportState flows through every node in the graph. Each specialist node
populates its own section; the critic reads all four; the writer combines
them into the final report_md.
"""

from typing import TypedDict


class Plan(TypedDict, total=False):
    company: str
    evidence: str


class ReportState(Plan):
    # ── Inputs (set once at graph entry) ─────────────────────────────────────
    doc_id: str
    user_id: str

    # ── Specialist outputs (populated by specialists_node) ────────────────────
    eligibility_section: str  # eligibility criteria analysis
    technical_section: str  # technical requirements analysis
    dates_section: str  # key dates and required documents
    risk_section: str  # risks, penalties, red flags

    # Chunk IDs cited across all specialists — used for report provenance
    citations: list[str]

    # ── Critic loop control ───────────────────────────────────────────────────
    critic_feedback: str  # what the critic wants improved (empty if passed)
    critic_passed: bool  # True → proceed to writer
    critic_iterations: int  # incremented each time specialists_node runs

    # ── Final output ──────────────────────────────────────────────────────────
    report_md: str  # markdown report produced by writer_node

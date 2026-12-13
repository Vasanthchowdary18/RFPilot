"""Pydantic schemas for the report generation API."""

from pydantic import BaseModel


class ReportRequest(BaseModel):
    doc_id: str


class ReportStatusResponse(BaseModel):
    report_id: str
    doc_id: str
    status: str  # queued | running | pending_review | approved | failed
    report_md: str = ""
    eligibility_section: str = ""
    technical_section: str = ""
    dates_section: str = ""
    risk_section: str = ""
    citations: list[str] = []
    critic_iterations: int = 0
    error: str = ""

"""Pydantic schemas for the company profile endpoint."""

from pydantic import BaseModel, Field


class CompanyProfileRequest(BaseModel):
    """Fields a user can set for their company.  All are optional so the same
    schema works for both initial save and partial updates."""

    turnover_usd: float | None = Field(default=None, ge=0, description="Annual turnover in USD")
    headcount: int | None = Field(default=None, ge=1, description="Number of employees")
    certifications: list[str] = Field(default_factory=list, description="e.g. ISO 27001, CMMI-3")
    tech_skills: list[str] = Field(default_factory=list, description="e.g. Python, AWS, LangChain")
    past_projects: list[str] = Field(
        default_factory=list,
        description="Short descriptions of relevant past engagements",
    )


class CompanyProfileResponse(CompanyProfileRequest):
    user_id: str

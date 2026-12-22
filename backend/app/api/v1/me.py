"""User self-service routes.

PUT /api/v1/me/company-profile  — upsert the authenticated user's company profile.
"""

from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_user
from app.db.mongo import get_db
from app.db.repositories.profile_repo import ProfileRepository
from app.schemas.profile import CompanyProfileRequest, CompanyProfileResponse

router = APIRouter(prefix="/me")


@router.put("/company-profile", response_model=CompanyProfileResponse)
async def upsert_company_profile(
    body: CompanyProfileRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> CompanyProfileResponse:
    user_id = str(current_user["_id"])
    repo = ProfileRepository(get_db())
    stored = await repo.upsert(user_id, body.model_dump())
    return CompanyProfileResponse(**stored)


@router.get("/company-profile", response_model=CompanyProfileResponse)
async def get_company_profile(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> CompanyProfileResponse:
    user_id = str(current_user["_id"])
    stored = await ProfileRepository(get_db()).find_by_user(user_id)
    return CompanyProfileResponse(**(stored or {"user_id": user_id}))

"""Jobs router — check background ingestion job status."""

from typing import Any

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.deps import get_current_user
from app.core.errors import AppError
from app.db.mongo import get_db
from app.db.repositories.job_repo import JobRepository
from app.schemas.document import JobStatusResponse

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase[Any] = Depends(get_db),
) -> JobStatusResponse:
    """Get the status of a background ingestion job."""
    repo = JobRepository(db)
    job = await repo.find_by_id(job_id)
    if not job or job["user_id"] != str(current_user["_id"]):
        raise AppError("JOB_NOT_FOUND", "Job not found", 404)
    return JobStatusResponse(
        job_id=str(job["_id"]),
        doc_id=job["doc_id"],
        status=job["status"],
        chunk_count=job.get("chunk_count"),
        error=job.get("error"),
    )

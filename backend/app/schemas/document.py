"""Pydantic schemas for document upload and job status responses."""

from enum import Enum

from pydantic import BaseModel


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class UploadResponse(BaseModel):
    """Returned immediately (202) after a PDF is stored; the caller polls job_id."""

    doc_id: str
    job_id: str
    filename: str
    status: JobStatus = JobStatus.queued


class JobStatusResponse(BaseModel):
    job_id: str
    doc_id: str
    status: JobStatus
    error: str | None = None
    # Counts filled in once the job completes.
    chunk_count: int | None = None

"""Document endpoints.

POST /api/v1/documents
  - Accepts a PDF upload (multipart/form-data)
  - Stores the file in GridFS
  - Creates a job record (status = queued)
  - Enqueues an ARQ task for background ingestion
  - Returns 202 Accepted with doc_id + job_id

GET /api/v1/documents/{doc_id}/status
  - Returns the current job status so the client can poll until done/failed

Long work (parsing, embedding) never runs inside a request — that's why we
return 202 immediately and let the ARQ worker do the heavy lifting.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request, UploadFile

from app.api.v1.deps import get_current_user
from app.core.errors import AppError, NotFoundError
from app.core.rate_limit import limit_upload
from app.core.uploads import storage_slot
from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.job_repo import JobRepository
from app.schemas.document import JobStatus, JobStatusResponse, UploadResponse

router = APIRouter(prefix="/documents")

_MAX_PDF_BYTES = 50 * 1024 * 1024  # 50 MB hard limit


@router.post("", response_model=UploadResponse, status_code=202)
async def upload_document(
    request: Request,
    file: UploadFile,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UploadResponse:
    """Upload a PDF, store it in GridFS, enqueue background ingestion."""
    # ── Validate ──────────────────────────────────────────────────────────────
    if file.content_type not in ("application/pdf", "application/octet-stream"):
        raise AppError("INVALID_FILE", "Only PDF files are accepted.", status_code=400)

    data = await file.read(_MAX_PDF_BYTES + 1)
    if len(data) > _MAX_PDF_BYTES:
        raise AppError("FILE_TOO_LARGE", "PDF must be under 50 MB.", status_code=413)
    if not data:
        raise AppError("EMPTY_FILE", "Uploaded file is empty.", status_code=400)
    if not data.startswith(b"%PDF-"):
        raise AppError("INVALID_FILE", "Choose a valid PDF document.", 400)

    user_id = str(current_user["_id"])
    db = get_db()

    # ── Store PDF in GridFS ───────────────────────────────────────────────────
    doc_repo = DocumentRepository(db)
    await limit_upload(user_id)
    async with storage_slot(user_id, len(data)):
        doc_id = await doc_repo.store(file.filename or "upload.pdf", data, user_id)

    # ── Create job record ─────────────────────────────────────────────────────
    job_repo = JobRepository(db)
    job_id = await job_repo.create(user_id, doc_id)

    # ── Enqueue ARQ task ──────────────────────────────────────────────────────
    # The ARQ pool is created once at startup and stored on app.state.
    arq_pool = request.app.state.arq_pool
    await arq_pool.enqueue_job("ingest_document", doc_id=doc_id, job_id=job_id, user_id=user_id)

    return UploadResponse(
        doc_id=doc_id,
        job_id=job_id,
        filename=file.filename or "upload.pdf",
    )


@router.get("/{doc_id}/status", response_model=JobStatusResponse)
async def get_document_status(
    doc_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> JobStatusResponse:
    """Return the ingestion job status for a document."""
    user_id = str(current_user["_id"])
    db = get_db()

    # Verify the document belongs to this user.
    doc_repo = DocumentRepository(db)
    if not await doc_repo.belongs_to_user(doc_id, user_id):
        raise NotFoundError("Document")

    # Find the most recent job for this doc.
    job = await db["jobs"].find_one(
        {"doc_id": doc_id, "user_id": user_id},
        sort=[("created_at", -1)],
    )
    if job is None:
        raise NotFoundError("Job")

    return JobStatusResponse(
        job_id=str(job["_id"]),
        doc_id=doc_id,
        status=JobStatus(job["status"]),
        error=job.get("error"),
        chunk_count=job.get("chunk_count"),
    )

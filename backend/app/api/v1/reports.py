"""Reports API — trigger and monitor LangGraph bid analysis report generation.

POST /api/v1/reports
  Validates the document is ingested, creates a report record, enqueues
  the generate_report ARQ task, returns 202 with report_id.

GET /api/v1/reports/{report_id}
  Polls report status and returns the full report when done.

POST /api/v1/reports/{report_id}/approve
  Human-in-the-loop: marks a pending_review report as approved.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.api.v1.deps import get_current_user
from app.core.errors import AppError, NotFoundError
from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.report_repo import ReportRepository
from app.schemas.report import ReportRequest, ReportStatusResponse

router = APIRouter(prefix="/reports")


@router.post("", response_model=ReportStatusResponse, status_code=202)
async def create_report(
    body: ReportRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ReportStatusResponse:
    """Queue a report generation job for an ingested document."""
    user_id = str(current_user["_id"])
    db = get_db()

    # Verify ownership
    doc_repo = DocumentRepository(db)
    if not await doc_repo.belongs_to_user(body.doc_id, user_id):
        raise NotFoundError("Document")

    # Verify document has been ingested
    chunk_count = await db["chunks"].count_documents(
        {"doc_id": body.doc_id, "user_id": user_id, "is_parent": False}
    )
    if chunk_count == 0:
        raise AppError(
            "NOT_INGESTED",
            "Document has not been ingested yet. Wait for the ingestion job to complete.",
            status_code=409,
        )

    # Create report record and enqueue ARQ job
    report_repo = ReportRepository(db)
    report_id = await report_repo.create(body.doc_id, user_id)

    await request.app.state.arq_pool.enqueue_job(
        "generate_report",
        report_id=report_id,
        doc_id=body.doc_id,
        user_id=user_id,
    )

    return ReportStatusResponse(report_id=report_id, doc_id=body.doc_id, status="queued")


@router.get("/{report_id}", response_model=ReportStatusResponse)
async def get_report(
    report_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ReportStatusResponse:
    """Get current status and content of a report."""
    user_id = str(current_user["_id"])
    db = get_db()
    report_repo = ReportRepository(db)

    doc = await report_repo.find(report_id, user_id)
    if doc is None:
        raise NotFoundError("Report")

    return ReportStatusResponse(
        report_id=str(doc["_id"]),
        doc_id=doc["doc_id"],
        status=doc["status"],
        report_md=doc.get("report_md", ""),
        eligibility_section=doc.get("eligibility_section", ""),
        technical_section=doc.get("technical_section", ""),
        dates_section=doc.get("dates_section", ""),
        risk_section=doc.get("risk_section", ""),
        citations=doc.get("citations", []),
        critic_iterations=doc.get("critic_iterations", 0),
        error=doc.get("error", ""),
    )


@router.post("/{report_id}/approve", response_model=ReportStatusResponse)
async def approve_report(
    report_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ReportStatusResponse:
    """Human-in-the-loop approval: mark a pending_review report as approved."""
    user_id = str(current_user["_id"])
    db = get_db()
    report_repo = ReportRepository(db)

    updated = await report_repo.approve(report_id, user_id)
    if not updated:
        raise AppError(
            "NOT_APPROVABLE",
            "Report not found or is not in pending_review status.",
            status_code=409,
        )

    doc = await report_repo.find(report_id, user_id)
    if doc is None:
        raise NotFoundError("Report")

    return ReportStatusResponse(
        report_id=str(doc["_id"]),
        doc_id=doc["doc_id"],
        status=doc["status"],
        report_md=doc.get("report_md", ""),
        citations=doc.get("citations", []),
        critic_iterations=doc.get("critic_iterations", 0),
    )

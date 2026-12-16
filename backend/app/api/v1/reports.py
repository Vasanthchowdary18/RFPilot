"""Reports API — trigger, monitor, and approve LangGraph bid analysis reports.

POST /api/v1/reports
  Queue a report generation job (rate-limited: 5 / day per user).

GET /api/v1/reports/{report_id}
  Poll report status + content (JSON).

GET /api/v1/reports/{report_id}/stream
  SSE stream: sends a 'status' event every 2 s until a terminal state is
  reached (pending_review | approved | failed).  The frontend listens here
  to show a live progress indicator without polling.

POST /api/v1/reports/{report_id}/approve
  Human-in-the-loop: marks a pending_review report as approved.

Week 5 addition: /stream SSE endpoint + REPORT_LIMITER rate limit.
"""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from jose import JWTError

from app.api.v1.deps import get_current_user
from app.core.errors import AppError, NotFoundError, UnauthorizedError
from app.core.rate_limit import REPORT_LIMITER
from app.core.security import decode_token
from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.report_repo import ReportRepository
from app.db.repositories.user_repo import UserRepository
from app.schemas.report import ReportRequest, ReportStatusResponse

router = APIRouter(prefix="/reports")

# Terminal report statuses — SSE stream closes on any of these.
_TERMINAL = {"pending_review", "approved", "failed"}


@router.post("", response_model=ReportStatusResponse, status_code=202)
async def create_report(
    body: ReportRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ReportStatusResponse:
    """Queue a report generation job for an ingested document."""
    user_id = str(current_user["_id"])

    # Rate limit: 5 reports per day to protect free-tier LLM quota.
    await REPORT_LIMITER.check(user_id)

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


async def _get_user_from_token(token: str) -> dict[str, Any]:
    """Resolve a raw JWT string to a user document.

    Used by the SSE endpoint because browser EventSource cannot send custom
    headers, so the access token is passed as a query param instead.
    """
    try:
        payload = decode_token(token)
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired token.") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Expected an access token.")

    user_id: str = str(payload["sub"])
    repo = UserRepository(get_db())
    user = await repo.find_by_id(user_id)
    if user is None:
        raise UnauthorizedError("User not found.")
    return user


@router.get("/{report_id}/stream")
async def stream_report_progress(
    report_id: str,
    # EventSource can't send Authorization headers — token passed as ?token=
    token: str = Query(..., description="Bearer access token (query param for EventSource)"),
) -> StreamingResponse:
    """SSE stream that pushes report status updates until a terminal state.

    Event format (text/event-stream):
        event: status
        data: {"report_id": "...", "status": "running"}

        event: done
        data: {"report_id": "...", "status": "pending_review"}

    The frontend EventSource closes on the 'done' event.
    Uses a 2-second poll interval — cheap for MongoDB and low enough latency
    for a human watching a progress bar.
    """
    current_user = await _get_user_from_token(token)
    user_id = str(current_user["_id"])
    db = get_db()
    repo = ReportRepository(db)

    async def _generate() -> AsyncGenerator[str, None]:
        last_status: str | None = None
        while True:
            doc = await repo.find(report_id, user_id)
            if doc is None:
                payload = json.dumps({"error": "Report not found"})
                yield f"event: error\ndata: {payload}\n\n"
                return

            status: str = doc["status"]

            # Send an event whenever status changes (or on first poll).
            if status != last_status:
                payload = json.dumps({"report_id": report_id, "status": status})
                yield f"event: status\ndata: {payload}\n\n"
                last_status = status

            if status in _TERMINAL:
                # Terminal state reached — send 'done' and close the stream.
                payload = json.dumps({"report_id": report_id, "status": status})
                yield f"event: done\ndata: {payload}\n\n"
                return

            await asyncio.sleep(2)

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # prevent nginx from buffering SSE
        },
    )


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

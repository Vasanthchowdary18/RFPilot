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
from typing import Any, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.v1.deps import get_current_user
from app.core.errors import AppError, NotFoundError
from app.core.rate_limit import REPORT_LIMITER
from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.report_repo import ReportRepository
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


@router.get("/{report_id}/stream")
async def stream_report_progress(
    report_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    """SSE stream that pushes report status updates until a terminal state.

    Event format (text/event-stream):
        event: status
        data: {"report_id": "...", "status": "running"}

        event: done
        data: {"report_id": "...", "status": "pending_review"}

    The frontend reader closes on the 'done' event.
    Uses a 2-second poll interval — cheap for MongoDB and low enough latency
    for a human watching a progress bar.
    """
    user_id = str(current_user["_id"])
    db = get_db()
    repo = ReportRepository(db)

    async def _generate() -> AsyncGenerator[str, None]:
        last_status = ""
        while True:
            doc = await repo.find(report_id, user_id)
            if doc is None:
                payload = json.dumps({"error": "Report not found"})
                yield f"event: error\ndata: {payload}\n\n"
                return

            status: str = doc["status"]

            # Send an event whenever status changes (or on first poll).
            stage = (doc.get("checkpoint") or {}).get("next", "plan")
            if status + stage != last_status:
                payload = json.dumps({"report_id": report_id, "status": status, "stage": stage})
                yield f"event: status\ndata: {payload}\n\n"
                last_status = status + stage

            if status in _TERMINAL:
                # Terminal state reached — send 'done' and close the stream.
                payload = json.dumps({"report_id": report_id, "status": status, "stage": stage})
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


@router.post("/{report_id}/retry", status_code=202)
async def retry_report(
    report_id: str, request: Request, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, str]:
    user_id = str(current_user["_id"])
    await REPORT_LIMITER.check(user_id)
    repo = ReportRepository(get_db())
    report = await repo.queue_retry(report_id, user_id)
    if not report:
        raise NotFoundError("Failed report")
    try:
        await request.app.state.arq_pool.enqueue_job(
            "generate_report", report_id=report_id, user_id=user_id, doc_id=report["doc_id"]
        )
    except Exception:
        await repo.set_failed(report_id, "Unable to enqueue retry")
        raise
    return {"status": "queued"}


@router.get("")
async def history(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    db = get_db()
    uid = str(current_user["_id"])
    rows = (
        await db["reports"]
        .find({"user_id": uid}, {"doc_id": 1, "status": 1, "created_at": 1, "updated_at": 1})
        .sort("_id", -1)
        .limit(100)
        .to_list(length=100)
    )
    ids = [ObjectId(row["doc_id"]) for row in rows if ObjectId.is_valid(row["doc_id"])]
    names = {
        str(file["_id"]): file["filename"]
        async for file in db["pdfs.files"].find(
            {"metadata.user_id": uid, "_id": {"$in": ids}}, {"filename": 1}
        )
    }
    for row in rows:
        row["report_id"] = str(row.pop("_id"))
        row["name"] = names.get(row["doc_id"], "Tender PDF")
    return rows


async def _owned(report_id: str, uid: str) -> dict[str, Any]:
    if not ObjectId.is_valid(report_id):
        raise NotFoundError("Report")
    report = await ReportRepository(get_db()).find(report_id, uid)
    if not report:
        raise NotFoundError("Report")
    return report


@router.get("/{report_id}/pdf")
async def source_pdf(
    report_id: str, current_user: dict[str, Any] = Depends(get_current_user)
) -> Response:
    uid = str(current_user["_id"])
    doc_id = (await _owned(report_id, uid))["doc_id"]
    repo = DocumentRepository(get_db())
    if not await repo.belongs_to_user(doc_id, uid):
        raise NotFoundError("Document")
    return Response(
        await repo.get_bytes(doc_id),
        media_type="application/pdf",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/{report_id}/evidence")
async def evidence(
    report_id: str, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    uid = str(current_user["_id"])
    report = await _owned(report_id, uid)
    query = {
        "user_id": uid,
        "doc_id": report["doc_id"],
        "chunk_id": {"$in": report.get("citations", [])},
    }
    fields = {"_id": 0, "chunk_id": 1, "page_start": 1, "page_end": 1, "text": 1}
    sources = await get_db()["chunks"].find(query, fields).sort("page_start", 1).to_list(length=100)
    return {
        "sources": sources,
        "checks": report.get("checks", []),
        "revision": report.get("revision", 0),
    }


class Check(BaseModel):
    requirement: str = Field(min_length=1, max_length=1500)
    page: int = Field(ge=1, le=100000)
    mandatory: bool
    result: Literal["Review", "Met", "Gap"]
    note: str = Field(max_length=500)


class Matrix(BaseModel):
    checks: list[Check] = Field(max_length=250)
    revision: int = Field(ge=0)


@router.put("/{report_id}/evidence")
async def save_checks(
    report_id: str, body: Matrix, current_user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, int]:
    uid = str(current_user["_id"])
    await _owned(report_id, uid)
    result = await get_db()["reports"].update_one(
        {
            "_id": ObjectId(report_id),
            "user_id": uid,
            "status": "pending_review",
            "revision": body.revision if body.revision else {"$in": [None, 0]},
        },
        {"$set": {"checks": [row.model_dump() for row in body.checks]}, "$inc": {"revision": 1}},
    )
    if not result.matched_count:
        raise AppError(
            "STALE", "Review changed or locked. Refresh before editing.", status_code=409
        )
    return {"revision": body.revision + 1}

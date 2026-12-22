"""ARQ background tasks.

ingest_document is the main ingestion task:
  1. Mark job as running
  2. Download PDF bytes from GridFS
  3. Parse (CPU) → section tree → parent-child chunks → embeddings (CPU)
     All CPU work runs in a threadpool via asyncio.get_event_loop().run_in_executor
     so the ARQ event loop stays free for other tasks.
  4. Store chunks in MongoDB (chunks collection)
  5. Mark job as done (with chunk count) or failed (with error message)

The `ctx` argument is ARQ's context dict — it carries the Redis connection and
any startup state we put in WorkerSettings.on_startup.
"""

import asyncio
from typing import Any

from app.db.mongo import get_db
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.job_repo import JobRepository
from app.ingestion.chunker import chunk_sections
from app.ingestion.embedder import embed_chunks
from app.ingestion.parser import parse_pdf
from app.ingestion.sectioner import detect_sections


async def ingest_document(ctx: dict[str, Any], *, doc_id: str, job_id: str, user_id: str) -> None:
    """Full ingestion pipeline for one PDF document."""
    db = get_db()
    job_repo = JobRepository(db)
    doc_repo = DocumentRepository(db)
    loop = asyncio.get_event_loop()

    await job_repo.set_running(job_id)

    try:
        # ── 1. Download PDF from GridFS ───────────────────────────────────────
        pdf_bytes = await doc_repo.get_bytes(doc_id)

        # ── 2. Parse + section + chunk + embed (all CPU — run in threadpool) ──
        def _cpu_pipeline() -> list[Any]:
            parsed = parse_pdf(pdf_bytes)
            sections = detect_sections(parsed)
            chunks = chunk_sections(sections, doc_id=doc_id, user_id=user_id)
            chunks = embed_chunks(chunks)
            return chunks

        chunks = await loop.run_in_executor(None, _cpu_pipeline)

        # ── 3. Store chunks in MongoDB ────────────────────────────────────────
        col = db["chunks"]
        if not any(not c.is_parent for c in chunks):
            raise ValueError("PDF contains no extractable text")
        if chunks:
            await col.delete_many({"doc_id": doc_id, "user_id": user_id})
            await col.insert_many(
                [
                    {
                        "chunk_id": c.chunk_id,
                        "doc_id": c.doc_id,
                        "user_id": c.user_id,
                        "section_heading": c.section_heading,
                        "section_level": c.section_level,
                        "page_start": c.page_start,
                        "page_end": c.page_end,
                        "text": c.text,
                        "is_parent": c.is_parent,
                        "parent_id": c.parent_id,
                        "embedding": c.embedding,
                    }
                    for c in chunks
                ]
            )

        child_count = sum(1 for c in chunks if not c.is_parent)
        await job_repo.set_done(job_id, chunk_count=child_count)

    except Exception as exc:
        message = "Unable to process this PDF. Check that it opens and is not password protected."
        if isinstance(exc, ValueError) and str(exc) == "PDF contains no extractable text":
            message = "No readable text found. Upload a searchable PDF or apply OCR first."
        await job_repo.set_failed(job_id, error=message)
        raise


async def generate_report(
    ctx: dict[str, Any], *, report_id: str, doc_id: str, user_id: str
) -> None:
    """Run the LangGraph agent team to generate a bid analysis report.

    Graph: specialists (×1–2) → critic loop → writer → done
    The final report_md and all specialist sections are saved to the reports
    collection with status 'pending_review', awaiting human approval.
    """
    db = get_db()
    from app.db.repositories.report_repo import ReportRepository

    report_repo = ReportRepository(db)
    report = await report_repo.find(report_id, user_id)
    if (
        not report
        or report["doc_id"] != doc_id
        or report["status"] in {"pending_review", "approved"}
    ):
        return
    await report_repo.set_running(report_id)

    try:
        from app.agents.graph import _should_continue, build_graph
        from app.core.logging import get_logger

        initial_state: dict[str, Any] = {
            "doc_id": doc_id,
            "user_id": user_id,
            "eligibility_section": "",
            "technical_section": "",
            "dates_section": "",
            "risk_section": "",
            "citations": [],
            "critic_feedback": "",
            "critic_passed": False,
            "critic_iterations": 0,
            "report_md": "",
        }

        saved = report.get("checkpoint") or {}
        result = saved.get("state", initial_state)
        start = saved.get("next", "plan")
        if start != "done":
            graph = build_graph(start)
            async for updates in graph.astream(
                result, config={"configurable": {"db": db}}, stream_mode="updates"
            ):
                for node, changes in updates.items():
                    result.update(changes)
                    stage = {"plan": "specialists", "specialists": "critic", "writer": "done"}.get(
                        node
                    )
                    if stage is None:
                        stage = "writer" if _should_continue(result) == "write" else "specialists"
                    await report_repo.checkpoint(report_id, user_id, stage, result)
                    get_logger(__name__).info("report_stage", report_id=report_id, stage=node)
        if not result.get("report_md"):
            raise ValueError("Writer returned no report")

        if not result.get("critic_passed"):
            result["report_md"] = (
                "> Review required. The critic could not verify all findings.\n\n"
                + result["report_md"]
            )
        await report_repo.set_done(
            report_id=report_id,
            report_md=result.get("report_md", ""),
            eligibility_section=result.get("eligibility_section", ""),
            technical_section=result.get("technical_section", ""),
            dates_section=result.get("dates_section", ""),
            risk_section=result.get("risk_section", ""),
            citations=result.get("citations", []),
            critic_iterations=result.get("critic_iterations", 0),
        )

    except Exception as exc:
        reason = "Analysis failed."
        if "NOT_FOUND" in str(exc) or "ModelNotFound" in type(exc).__name__:
            reason = "Analysis model unavailable. Check the configured model."
        elif (
            getattr(exc, "status_code", None) == 429
            or "429" in str(exc)
            or "RateLimit" in type(exc).__name__
        ):
            reason = "Model quota reached. Wait for the limit to reset."
        elif isinstance(exc, TimeoutError):
            reason = "Analysis timed out."
        await report_repo.set_failed(report_id, error=reason + " Retry from saved progress.")
        raise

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
import traceback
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
        if chunks:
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

    except Exception:
        error_msg = traceback.format_exc()
        await job_repo.set_failed(job_id, error=error_msg[-2000:])  # cap at 2 KB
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
    await report_repo.set_running(report_id)

    try:
        from app.agents.graph import build_graph

        graph = build_graph()

        initial_state = {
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

        result = await graph.ainvoke(
            initial_state,
            config={"configurable": {"db": db}},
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

    except Exception:
        error_msg = traceback.format_exc()
        await report_repo.set_failed(report_id, error=error_msg[-2000:])
        raise

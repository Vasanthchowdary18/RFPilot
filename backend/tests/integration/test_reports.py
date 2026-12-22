"""Integration tests for the reports API.

Tests run against a real MongoDB (local atlas-local container) and Redis.
LLM calls are mocked so the tests stay offline.

Coverage:
  - POST /reports: queued successfully
  - POST /reports: 409 when doc not ingested
  - POST /reports: 404 when doc belongs to another user
  - GET /reports/{id}: returns queued status
  - GET /reports/{id}/stream: SSE stream returns status events
  - POST /reports/{id}/approve: approves a pending_review report
  - POST /reports/{id}/approve: 409 on wrong status
"""

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

# ── Helpers ───────────────────────────────────────────────────────────────────


async def _signup_login(client: AsyncClient, email: str = "rept@test.com") -> str:
    await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "Test1234!", "full_name": "T", "company_name": "C"},
    )
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Test1234!"},
    )
    return str(r.json()["access_token"])


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _upload_and_wait(
    client: AsyncClient,
    token: str,
    db: Any,
    mock_enqueue: Any,
) -> str:
    """Upload a 5-byte fake PDF and manually insert a chunk so ingestion looks done."""
    fake_pdf = b"%PDF-1.4 fake"
    mock_enqueue.return_value = None

    r = await client.post(
        "/api/v1/documents",
        files={"file": ("test.pdf", fake_pdf, "application/pdf")},
        headers=_auth(token),
    )
    assert r.status_code == 202, r.text
    doc_id = r.json()["doc_id"]

    # Simulate ingestion: insert one child chunk so chunk_count > 0.
    from bson import ObjectId

    await db["chunks"].insert_one(
        {
            "chunk_id": "ck1",
            "doc_id": doc_id,
            "user_id": str(ObjectId()),  # real user_id comes from token; use a placeholder
            "text": "dummy",
            "is_parent": False,
            "embedding": [0.0] * 384,
        }
    )
    return doc_id


# ── POST /reports ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_report_queued(async_client: AsyncClient, db: Any) -> None:
    token = await _signup_login(async_client, "rpt1@test.com")

    fake_pdf = b"%PDF-1.4 fake"
    with patch("app.workers.tasks.ingest_document"):
        r_up = await async_client.post(
            "/api/v1/documents",
            files={"file": ("t.pdf", fake_pdf, "application/pdf")},
            headers=_auth(token),
        )
    assert r_up.status_code == 202
    doc_id = r_up.json()["doc_id"]

    # Determine the user_id from the JWT so we can insert a chunk owned by them.
    from app.core.security import decode_token

    payload = decode_token(token)
    user_id = payload["sub"]
    await db["chunks"].insert_one(
        {
            "chunk_id": "ck_rpt1",
            "doc_id": doc_id,
            "user_id": user_id,
            "text": "x",
            "is_parent": False,
            "embedding": [0.0] * 384,
        }
    )

    with patch("app.api.v1.reports.REPORT_LIMITER") as mock_limiter:
        mock_limiter.check = AsyncMock(return_value=None)
        r = await async_client.post(
            "/api/v1/reports",
            json={"doc_id": doc_id},
            headers=_auth(token),
        )

    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued"
    assert "report_id" in body


@pytest.mark.asyncio
async def test_create_report_409_not_ingested(async_client: AsyncClient) -> None:
    token = await _signup_login(async_client, "rpt2@test.com")

    fake_pdf = b"%PDF-1.4 fake"
    with patch("app.workers.tasks.ingest_document"):
        r_up = await async_client.post(
            "/api/v1/documents",
            files={"file": ("t.pdf", fake_pdf, "application/pdf")},
            headers=_auth(token),
        )
    doc_id = r_up.json()["doc_id"]

    # No chunks inserted → NOT_INGESTED
    with patch("app.api.v1.reports.REPORT_LIMITER") as mock_limiter:
        mock_limiter.check = AsyncMock(return_value=None)
        r = await async_client.post(
            "/api/v1/reports",
            json={"doc_id": doc_id},
            headers=_auth(token),
        )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "NOT_INGESTED"


@pytest.mark.asyncio
async def test_create_report_404_wrong_user(async_client: AsyncClient) -> None:
    t1 = await _signup_login(async_client, "rpt3a@test.com")
    t2 = await _signup_login(async_client, "rpt3b@test.com")

    fake_pdf = b"%PDF-1.4 fake"
    with patch("app.workers.tasks.ingest_document"):
        r_up = await async_client.post(
            "/api/v1/documents",
            files={"file": ("t.pdf", fake_pdf, "application/pdf")},
            headers=_auth(t1),
        )
    doc_id = r_up.json()["doc_id"]

    # User 2 tries to generate report on user 1's document
    with patch("app.api.v1.reports.REPORT_LIMITER") as mock_limiter:
        mock_limiter.check = AsyncMock(return_value=None)
        r = await async_client.post(
            "/api/v1/reports",
            json={"doc_id": doc_id},
            headers=_auth(t2),
        )
    assert r.status_code == 404


# ── GET /reports/{id} ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_report_returns_queued(async_client: AsyncClient, db: Any) -> None:
    token = await _signup_login(async_client, "rpt4@test.com")
    from app.core.security import decode_token

    payload = decode_token(token)
    user_id = payload["sub"]

    # Insert a report record directly.
    from app.db.repositories.report_repo import ReportRepository

    report_repo = ReportRepository(db)
    report_id = await report_repo.create("fakdoc1", user_id)

    r = await async_client.get(f"/api/v1/reports/{report_id}", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["status"] == "queued"
    assert r.json()["report_id"] == report_id


@pytest.mark.asyncio
async def test_get_report_404_wrong_user(async_client: AsyncClient, db: Any) -> None:
    t1 = await _signup_login(async_client, "rpt5a@test.com")
    t2 = await _signup_login(async_client, "rpt5b@test.com")

    from app.core.security import decode_token
    from app.db.repositories.report_repo import ReportRepository

    payload = decode_token(t1)
    user_id_1 = payload["sub"]
    report_id = await ReportRepository(db).create("fakdoc2", user_id_1)

    r = await async_client.get(f"/api/v1/reports/{report_id}", headers=_auth(t2))
    assert r.status_code == 404


# ── POST /reports/{id}/approve ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_approve_report(async_client: AsyncClient, db: Any) -> None:
    token = await _signup_login(async_client, "rpt6@test.com")
    from app.core.security import decode_token
    from app.db.repositories.report_repo import ReportRepository

    payload = decode_token(token)
    user_id = payload["sub"]
    repo = ReportRepository(db)
    report_id = await repo.create("fakdoc3", user_id)

    # Manually move to pending_review
    await repo.set_done(
        report_id=report_id,
        report_md="# Report",
        eligibility_section="e",
        technical_section="t",
        dates_section="d",
        risk_section="r",
        citations=[],
        critic_iterations=1,
    )

    r = await async_client.post(f"/api/v1/reports/{report_id}/approve", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["status"] == "approved"


@pytest.mark.asyncio
async def test_approve_report_409_wrong_status(async_client: AsyncClient, db: Any) -> None:
    token = await _signup_login(async_client, "rpt7@test.com")
    from app.core.security import decode_token
    from app.db.repositories.report_repo import ReportRepository

    payload = decode_token(token)
    user_id = payload["sub"]
    repo = ReportRepository(db)
    report_id = await repo.create("fakdoc4", user_id)
    # Status is 'queued' — not approvable

    r = await async_client.post(f"/api/v1/reports/{report_id}/approve", headers=_auth(token))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "NOT_APPROVABLE"


# ── GET /reports/{id}/stream ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_stream_report_emits_done_event(async_client: AsyncClient, db: Any) -> None:
    """SSE stream should emit a 'done' event once a terminal status is set."""
    token = await _signup_login(async_client, "rpt8@test.com")
    from app.core.security import decode_token
    from app.db.repositories.report_repo import ReportRepository

    payload = decode_token(token)
    user_id = payload["sub"]
    repo = ReportRepository(db)
    report_id = await repo.create("fakdoc5", user_id)

    # Set a terminal state before the stream starts so it closes immediately.
    await repo.set_done(
        report_id=report_id,
        report_md="# Done",
        eligibility_section="",
        technical_section="",
        dates_section="",
        risk_section="",
        citations=[],
        critic_iterations=1,
    )

    r = await async_client.get(
        f"/api/v1/reports/{report_id}/stream",
        headers={**_auth(token), "Accept": "text/event-stream"},
    )
    assert r.status_code == 200
    text = r.text
    assert "event: done" in text
    assert "pending_review" in text


@pytest.mark.asyncio
async def test_resume_writer_and_approve(async_client: AsyncClient, db: Any) -> None:
    from app.core.security import decode_token
    from app.db.repositories.report_repo import ReportRepository
    from app.workers.tasks import generate_report

    token = await _signup_login(async_client, "resume@test.com")
    uid = decode_token(token)["sub"]
    headers = _auth(token)
    profile = {"headcount": 234}
    path = "/api/v1/me/company-profile"
    assert (await async_client.put(path, headers=headers, json=profile)).is_success
    assert (await async_client.get(path, headers=headers)).json()["headcount"] == 234
    repo = ReportRepository(db)
    rid = await repo.create("fixture", uid)
    kwargs = dict(report_id=rid, doc_id="fixture", user_id=uid)
    from types import SimpleNamespace

    specialist = AsyncMock(return_value=SimpleNamespace(content="Evidence on page 1"))
    critic = AsyncMock(return_value=SimpleNamespace(content="PASSED: yes"))
    writer = AsyncMock(side_effect=[RuntimeError("offline"), SimpleNamespace(content="# Review")])
    source = [{"chunk_id": "source", "text": "Evidence", "page_start": 1, "page_end": 1}]
    with (
        patch("app.agents.nodes.specialists.retrieve_chunks", AsyncMock(return_value=source)),
        patch(
            "app.agents.nodes.specialists.get_report_llm",
            return_value=SimpleNamespace(ainvoke=specialist),
        ),
        patch(
            "app.agents.nodes.critic.get_report_llm", return_value=SimpleNamespace(ainvoke=critic)
        ),
        patch(
            "app.agents.nodes.writer.get_report_llm", return_value=SimpleNamespace(ainvoke=writer)
        ),
    ):
        with pytest.raises(RuntimeError, match="offline"):
            await generate_report({}, **kwargs)
        failed = await repo.find(rid, uid)
        assert failed and failed["checkpoint"]["next"] == "writer"
        assert "234" in failed["checkpoint"]["state"]["company"]
        assert not await repo.queue_retry(rid, "different-owner")
        assert await repo.queue_retry(rid, uid)
        await generate_report({}, **kwargs)
        assert specialist.await_count == 4
        assert critic.await_count == 1
    ready = await repo.find(rid, uid)
    assert ready and ready["status"] == "pending_review" and "checkpoint" not in ready
    response = await async_client.post(f"/api/v1/reports/{rid}/approve", headers=headers)
    assert response.json()["status"] == "approved"


@pytest.mark.asyncio
async def test_review_workspace(async_client: AsyncClient, db: Any) -> None:
    from app.core.security import decode_token
    from app.db.repositories.document_repo import DocumentRepository

    owner = await _signup_login(async_client, "review@test.com")
    uid = decode_token(owner)["sub"]
    other = _auth(await _signup_login(async_client, "other-review@test.com"))
    headers = _auth(owner)
    pdf = b"%PDF-1.4 fake"
    doc_id = await DocumentRepository(db).store("source.pdf", pdf, uid)
    result = await db["reports"].insert_one(
        {"user_id": uid, "doc_id": doc_id, "status": "pending_review", "citations": ["a"]}
    )
    await db["chunks"].insert_one(
        {"user_id": uid, "doc_id": doc_id, "chunk_id": "a", "page_start": 1, "text": "Must"}
    )
    base = "/api/v1/reports"
    url = f"{base}/{result.inserted_id}"
    assert (await async_client.get(base, headers=headers)).json()[0]["name"] == "source.pdf"
    assert (await async_client.get(base, headers=other)).json() == []
    for endpoint in ("/pdf", "/evidence"):
        assert (await async_client.get(url + endpoint, headers=other)).status_code == 404
    assert (await async_client.get(url + "/pdf", headers=headers)).content == pdf
    path = url + "/evidence"
    assert (await async_client.get(path, headers=headers)).json()["sources"][0]["text"] == "Must"
    body = {
        "revision": 0,
        "checks": [
            {"requirement": "Test", "page": 1, "mandatory": True, "result": "Gap", "note": ""}
        ],
    }
    assert (await async_client.put(path, headers=other, json=body)).status_code == 404
    assert (await async_client.put(path, headers=headers, json=body)).json() == {"revision": 1}
    assert (await async_client.put(path, headers=headers, json=body)).status_code == 409
    await db["reports"].update_one({"_id": result.inserted_id}, {"$set": {"status": "approved"}})
    body["revision"] = 1
    assert (await async_client.put(path, headers=headers, json=body)).status_code == 409


@pytest.mark.asyncio
async def test_workspace_routes(async_client: AsyncClient, db: Any) -> None:
    import pymupdf

    from app.core.security import decode_token
    from app.schemas.ask import AskResponse, ChunkResult

    owner = await _signup_login(async_client, "workspace@test.com")
    uid = decode_token(owner)["sub"]
    other = _auth(await _signup_login(async_client, "other-workspace@test.com"))
    headers = _auth(owner)
    base = "/api/v1/workspace"
    path = base + "/library"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), "Qualified engineers")
        data = pdf.tobytes()
    response = await async_client.post(
        path + "?category=Resume",
        headers=headers,
        files={"file": ("cv.pdf", data, "application/pdf")},
    )
    assert response.status_code == 200, response.text
    item = response.json()["id"]
    assert (await async_client.get(path + "?q=engineers", headers=headers)).json()[0]["pages"][0][
        "page"
    ] == 1
    assert (await async_client.get(path, headers=other)).json() == []
    assert (await async_client.delete(path + "/" + item, headers=other)).status_code == 404
    report = await db["reports"].insert_one({"user_id": uid, "doc_id": "test", "report_md": "test"})
    url = base + "/" + str(report.inserted_id) + "/chat"
    question = {"question": "What is the submission date?"}
    assert (await async_client.post(url, headers=other, json=question)).status_code == 404
    passage = ChunkResult(
        chunk_id="a", text="Due May 1", section_heading="", page_start=4, page_end=5, rerank_score=1
    )
    with (
        patch(
            "app.api.v1.workspace.ask",
            return_value=AskResponse(
                doc_id="test", question="Due date?", rewritten_query="", chunks=[passage]
            ),
        ),
        patch("app.api.v1.workspace.generate", side_effect=["May 1 [1]", "May 1 [9]"]),
    ):
        answer = await async_client.post(url, headers=headers, json=question)
        assert answer.json()["sources"][0]["start"] == 4
        invalid = await async_client.post(url, headers=headers, json=question)
        assert invalid.json()["sources"] == []
    assert (await async_client.delete(path + "/" + item, headers=headers)).status_code == 200

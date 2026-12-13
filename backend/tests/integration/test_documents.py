"""Integration tests for document upload and job status polling.

These tests upload a minimal in-memory PDF and verify:
  - 202 is returned with doc_id + job_id
  - GET /{doc_id}/status returns queued/running/done
  - Unauthenticated upload returns 401
  - Non-PDF upload returns 400
"""

import io

import pytest
from httpx import AsyncClient

# Minimal valid PDF — 1 page, "Hello RFPilot" text, ~600 bytes.
# Generated with: fitz.open() → new page → insert_text → tobytes()
_MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R"
    b"/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
    b"4 0 obj<</Length 44>>\nstream\nBT /F1 12 Tf 100 700 Td"
    b" (Hello RFPilot) Tj ET\nendstream\nendobj\n"
    b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
    b"xref\n0 6\n0000000000 65535 f \n"
    b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n9\n%%EOF"
)


async def _signup_and_get_token(client: AsyncClient, email: str) -> str:
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "testpass123", "full_name": "Doc Tester"},
    )
    # May already exist from a previous test run; login instead.
    if resp.status_code == 409:
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "testpass123"},
        )
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_upload_returns_202_with_ids(client: AsyncClient) -> None:
    token = await _signup_and_get_token(client, "doctest@example.com")
    response = await client.post(
        "/api/v1/documents",
        files={"file": ("test.pdf", io.BytesIO(_MINIMAL_PDF), "application/pdf")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 202
    body = response.json()
    assert "doc_id" in body
    assert "job_id" in body
    assert body["status"] == "queued"
    assert body["filename"] == "test.pdf"


@pytest.mark.asyncio
async def test_upload_without_token_returns_401(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/documents",
        files={"file": ("test.pdf", io.BytesIO(_MINIMAL_PDF), "application/pdf")},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_upload_non_pdf_returns_400(client: AsyncClient) -> None:
    token = await _signup_and_get_token(client, "doctest@example.com")
    response = await client.post(
        "/api/v1/documents",
        files={"file": ("note.txt", io.BytesIO(b"hello"), "text/plain")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_FILE"


@pytest.mark.asyncio
async def test_status_returns_job_for_uploaded_doc(client: AsyncClient) -> None:
    token = await _signup_and_get_token(client, "doctest@example.com")
    upload = await client.post(
        "/api/v1/documents",
        files={"file": ("test2.pdf", io.BytesIO(_MINIMAL_PDF), "application/pdf")},
        headers={"Authorization": f"Bearer {token}"},
    )
    doc_id = upload.json()["doc_id"]

    status_resp = await client.get(
        f"/api/v1/documents/{doc_id}/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["doc_id"] == doc_id
    assert body["status"] in ("queued", "running", "done", "failed")


@pytest.mark.asyncio
async def test_status_for_another_users_doc_returns_404(client: AsyncClient) -> None:
    # Upload as user A.
    token_a = await _signup_and_get_token(client, "usera_doc@example.com")
    upload = await client.post(
        "/api/v1/documents",
        files={"file": ("a.pdf", io.BytesIO(_MINIMAL_PDF), "application/pdf")},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    doc_id = upload.json()["doc_id"]

    # Try to access as user B.
    token_b = await _signup_and_get_token(client, "userb_doc@example.com")
    response = await client.get(
        f"/api/v1/documents/{doc_id}/status",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert response.status_code == 404

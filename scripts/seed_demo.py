"""Seed a demo user, upload an RFP PDF, wait for ingestion, then print the doc_id.

Usage:
    cd RFPilot
    python scripts/seed_demo.py --pdf path/to/rfp.pdf

The doc_id printed at the end can be pasted into eval/golden/sample.jsonl to
run retrieval evaluation.  Set EVAL_EMAIL / EVAL_PASSWORD env vars to override
the defaults; the script signs up the user if they don't exist yet.

Environment variables (read from .env automatically):
    API_BASE        default: http://localhost:8000
    EVAL_EMAIL      default: demo@rfpilot.dev
    EVAL_PASSWORD   default: DemoPass1234!
"""

import argparse
import os
import sys
import time

import httpx
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

API_BASE = os.environ.get("API_BASE", "http://localhost:8000")
EMAIL = os.environ.get("EVAL_EMAIL", "demo@rfpilot.dev")
PASSWORD = os.environ.get("EVAL_PASSWORD", "DemoPass1234!")


def _signup_or_login(client: httpx.Client) -> str:
    """Return an access_token, creating the demo user if needed."""
    client.post(
        "/api/v1/auth/signup",
        json={
            "email": EMAIL,
            "password": PASSWORD,
            "full_name": "Demo User",
            "company_name": "Demo Corp",
        },
    )  # 201 on first run, 409 thereafter — both are fine
    resp = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    resp.raise_for_status()
    return str(resp.json()["access_token"])


def _upload(client: httpx.Client, token: str, pdf_path: str) -> tuple[str, str]:
    """Upload the PDF and return (doc_id, job_id)."""
    with open(pdf_path, "rb") as f:
        resp = client.post(
            "/api/v1/documents",
            files={"file": (os.path.basename(pdf_path), f, "application/pdf")},
            headers={"Authorization": f"Bearer {token}"},
        )
    resp.raise_for_status()
    data = resp.json()
    return str(data["doc_id"]), str(data["job_id"])


def _poll_job(client: httpx.Client, token: str, job_id: str, max_wait: int = 600) -> None:
    """Poll the job until done or failed; raise on failure."""
    deadline = time.time() + max_wait
    while time.time() < deadline:
        resp = client.get(
            f"/api/v1/jobs/{job_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        body = resp.json()
        status = body["status"]
        print(f"  job status: {status}", flush=True)
        if status == "done":
            print(f"  chunk_count: {body.get('chunk_count', '?')}")
            return
        if status == "failed":
            print(f"  error: {body.get('error', '')}", file=sys.stderr)
            raise RuntimeError("Ingestion job failed")
        time.sleep(10)
    raise TimeoutError(f"Job {job_id} did not finish within {max_wait}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed demo RFP document")
    parser.add_argument("--pdf", required=True, help="Path to the RFP PDF file")
    parser.add_argument(
        "--max-wait", type=int, default=600, help="Max seconds to wait for ingestion"
    )
    args = parser.parse_args()

    if not os.path.exists(args.pdf):
        print(f"ERROR: file not found: {args.pdf}", file=sys.stderr)
        sys.exit(1)

    print(f"Connecting to {API_BASE} ...")
    with httpx.Client(base_url=API_BASE, timeout=60) as client:
        token = _signup_or_login(client)
        print(f"Logged in as {EMAIL}")

        print(f"Uploading {args.pdf} ...")
        doc_id, job_id = _upload(client, token, args.pdf)
        print(f"  doc_id : {doc_id}")
        print(f"  job_id : {job_id}")

        print("Waiting for ingestion ...")
        _poll_job(client, token, job_id, max_wait=args.max_wait)

    print("\n" + "=" * 50)
    print(f"DOC_ID: {doc_id}")
    print("=" * 50)
    print(
        "\nPaste this doc_id into eval/golden/sample.jsonl to run eval:\n"
        f'  "doc_id": "{doc_id}"'
    )


if __name__ == "__main__":
    main()

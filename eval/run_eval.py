"""Retrieval evaluation — measures Hit Rate and MRR against a golden set.

Usage:
    cd RFPilot
    python eval/run_eval.py --golden eval/golden/sample.jsonl --top-k 5

Metrics:
  Hit Rate  — fraction of questions where at least one retrieved chunk
              contains an expected keyword.
  MRR       — Mean Reciprocal Rank: 1/rank of the first hit, averaged across
              questions. Rewards finding the right chunk early.

Why these metrics?
  They're cheap to compute (no LLM judge needed), interpretable, and standard
  in retrieval literature. A hit rate >0.8 and MRR >0.6 is a good baseline
  for a small golden set.

The script calls the live /api/v1/ask endpoint directly, so both the API
server and Docker containers must be running.
"""

import time
import fitz
import argparse
import json
import os
import sys

import httpx
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

API_BASE = os.environ.get("API_BASE", "http://localhost:8000")
EMAIL = os.environ.get("EVAL_EMAIL", "eval@rfpilot.dev")
PASSWORD = os.environ.get("EVAL_PASSWORD", "evalpassword123")


def _login() -> str:
    """Sign up (ignore 409) then log in and return access_token."""
    with httpx.Client(base_url=API_BASE) as client:
        signup = client.post("/api/v1/auth/signup", json={"email": EMAIL, "password": PASSWORD, "full_name": "Evaluation User"})
        if signup.status_code != 409:
            signup.raise_for_status()
        resp = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
        resp.raise_for_status()
        return str(resp.json()["access_token"])


def _ask(token: str, doc_id: str, question: str, top_k: int) -> list[str]:
    """Call /ask and return list of chunk texts."""
    with httpx.Client(base_url=API_BASE, timeout=60) as client:
        resp = client.post(
            "/api/v1/ask",
            json={"doc_id": doc_id, "question": question},
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code != 200:
            print(f"  ERROR {resp.status_code}: {resp.text[:200]}")
            return []
        return [c["text"] for c in resp.json()["chunks"][:top_k]]


def _hit(texts: list[str], keywords: list[str]) -> tuple[bool, int]:
    """Return (hit, rank) where rank is 1-indexed position of first hit (0 if none)."""
    for rank, text in enumerate(texts, start=1):
        text_lower = text.lower()
        if any(kw.lower() in text_lower for kw in keywords):
            return True, rank
    return False, 0


def seed(token: str, facts: list[str]) -> str:
    """Generate a small synthetic tender. Never read a customer PDF."""
    with fitz.open() as pdf:
        for i, fact in enumerate(facts, 1):
            page = pdf.new_page()
            page.insert_text((55, 75), f"{i}. Tender requirement {i}", fontsize=18)
            page.insert_textbox((55, 105, 535, 750), fact + " Include documentary evidence in the proposal.")
        data = pdf.tobytes()
    with httpx.Client(base_url=API_BASE, headers={"Authorization": f"Bearer {token}"}, timeout=120) as client:
        response = client.post("/api/v1/documents", files={"file": ("fixture.pdf", data, "application/pdf")})
        response.raise_for_status()
        job = response.json()
        for _ in range(180):
            time.sleep(2)
            status = client.get("/api/v1/jobs/" + job["job_id"])
            status.raise_for_status()
            if status.json()["status"] == "failed":
                raise RuntimeError("Ingestion failed. See worker log.")
            if status.json()["status"] == "done":
                time.sleep(8)
                return str(job["doc_id"])
    raise TimeoutError("Ingestion timed out")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate retrieval quality")
    parser.add_argument("--golden", default="eval/golden/sample.jsonl")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    with open(args.golden) as f:
        examples = [json.loads(line) for line in f if line.strip()]

    # Filter out placeholder entries.
    examples = [e for e in examples if e["doc_id"] != "REPLACE_WITH_YOUR_DOC_ID"]
    if not examples:
        print("No examples with real doc_ids found in golden set.")
        print(f"Edit {args.golden} and replace REPLACE_WITH_YOUR_DOC_ID with your actual doc_id.")
        sys.exit(1)

    print(f"Running eval on {len(examples)} examples (top_k={args.top_k})...")
    token = _login()

    fixtures = [row for row in examples if row["doc_id"] == "fixture"]
    if fixtures:
        doc_id = seed(token, [row["fact"] for row in fixtures])
        for row in fixtures:
            row["doc_id"] = doc_id
    hits = 0
    reciprocal_ranks: list[float] = []

    for ex in examples:
        print(f"\nQ: {ex['question']}")
        texts = _ask(token, ex["doc_id"], ex["question"], args.top_k)
        hit, rank = _hit(texts, ex["expected_keywords"])
        hits += int(hit)
        reciprocal_ranks.append(1.0 / rank if rank > 0 else 0.0)
        status = f"HIT (rank {rank})" if hit else "MISS"
        print(f"  {status} | keywords: {ex['expected_keywords']}")

    n = len(examples)
    hit_rate = hits / n
    mrr = sum(reciprocal_ranks) / n

    print(f"\n{'=' * 40}")
    print(f"Hit Rate : {hit_rate:.2%}  ({hits}/{n})")
    print(f"MRR      : {mrr:.3f}")
    print(f"{'=' * 40}")

    if hit_rate < 0.60:
        raise SystemExit("Hit rate below 60%")

    # Write baseline.json if it doesn't exist yet.
    baseline_path = os.path.join(os.path.dirname(__file__), "baseline.json")
    if not os.path.exists(baseline_path):
        with open(baseline_path, "w") as f:
            json.dump({"hit_rate": hit_rate, "mrr": mrr, "top_k": args.top_k}, f, indent=2)
        print(f"Baseline saved to {baseline_path}")
    else:
        with open(baseline_path) as f:
            baseline = json.load(f)
        print(f"\nBaseline: hit_rate={baseline['hit_rate']:.2%}, mrr={baseline['mrr']:.3f}")
        if hit_rate < baseline["hit_rate"] - 0.1 or mrr < baseline["mrr"] - 0.05:
            print("WARNING: Retrieval quality regressed vs baseline!")
            sys.exit(1)
        else:
            print("OK: No regression vs baseline.")


if __name__ == "__main__":
    main()

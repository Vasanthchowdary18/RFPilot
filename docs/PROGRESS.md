# RFPilot — Progress Log

---

## Week 3 — Hybrid RAG + Eval
**Status:** Complete
**Goal:** Given a question + doc_id, retrieve the most relevant RFP chunks via hybrid search.

### Done
- [x] `scripts/create_indexes.py` — creates Atlas Vector Search + Atlas Search (BM25) indexes
- [x] `app/llm/gateway.py` — LLM gateway (Groq llama-3.3-70b-versatile, lazy singleton)
- [x] `app/config.py` — added `groq_api_key` setting
- [x] `app/retrieval/query_rewriter.py` — rewrites user question via LLM; falls back to original on error
- [x] `app/retrieval/vector.py` — `$vectorSearch` with pre-filter on user_id + doc_id + is_parent
- [x] `app/retrieval/bm25.py` — `$search` (Atlas Search BM25) with compound filter
- [x] `app/retrieval/rrf.py` — Reciprocal Rank Fusion merges both result lists
- [x] `app/retrieval/reranker.py` — fastembed cross-encoder (ms-marco-MiniLM-L-6-v2) reranks top 20 → top 5
- [x] `app/retrieval/context.py` — parent chunk expansion (small-to-big)
- [x] `POST /api/v1/ask` — full pipeline: rewrite → vector+BM25 → RRF → rerank → parent expand
- [x] `eval/golden/sample.jsonl` — 5 golden questions with expected keywords
- [x] `eval/run_eval.py` — hit rate + MRR evaluation script
- [x] Unit tests (8): rrf (5), query_rewriter (3)

### Next
- Week 4: LangGraph agent team (planner, eligibility, technical, dates+docs, risk specialists, critic, writer)

### Open questions
- Atlas Vector Search requires Atlas cluster (not local docker). Index creation will work once pointed at Atlas free tier.
- Need GROQ_API_KEY in .env to use query rewriting (get free at console.groq.com)

### Measured numbers
- Unit tests: 19/19 pass
- Integration tests: 15/15 pass
- Total: 44/44 pass, ~17.9 s
- ruff: 0 errors (57 files)
- mypy: 0 errors (45 source files)

### Manual end-to-end test (2026-12-13)
- Uploaded real IT services RFP PDF (PNB Gilts AMC & FMS RFP)
- POST /api/v1/ask → 200 OK
- Question: "What are the eligibility criteria for bidders?"
- Top chunk (rerank score 6.71): full eligibility criteria table retrieved correctly
- Cross-encoder ranked most relevant chunk first
- Query rewriter fell back to original question (GROQ_API_KEY not set — expected fallback)
- Atlas SSL fix: use certifi.where() as tlsCAFile; also whitelist current IP in Atlas Network Access

---

## Week 2 — Ingestion Pipeline
**Status:** Complete
**Goal:** Upload PDF → parse → section → chunk → embed → store in Mongo; ARQ background worker; job polling.

### Done
- [x] `schemas/document.py` — `JobStatus` enum, `UploadResponse`, `JobStatusResponse`
- [x] `db/repositories/job_repo.py` — create/find/set_running/set_done/set_failed; ObjectId-keyed
- [x] `db/repositories/document_repo.py` — GridFS store/get_bytes/get_metadata/belongs_to_user
- [x] `POST /api/v1/documents` — validates PDF, stores in GridFS, creates job, enqueues ARQ, returns 202
- [x] `GET /api/v1/documents/{doc_id}/status` — ownership check + job polling
- [x] `workers/settings.py` — `WorkerSettings` with `max_jobs=4`, `job_timeout=600`
- [x] `ingestion/parser.py` — PyMuPDF primary + pdfplumber fallback for sparse pages
- [x] `ingestion/sectioner.py` — regex heading detection; builds Section tree with page ranges
- [x] `ingestion/chunker.py` — parent (512 tok / ~2048 chars) + child (128 tok / ~512 chars) chunks
- [x] `ingestion/embedder.py` — fastembed BAAI/bge-small-en-v1.5 (384-dim); only child chunks embedded
- [x] `workers/tasks.py` — `ingest_document` ARQ task: set_running → parse → section → chunk → embed → insert_many → set_done
- [x] Unit tests (11): chunker (6), sectioner (5)
- [x] Integration tests (5): 202 upload, 401 no token, 400 non-PDF, status polling, 404 wrong user
- [x] conftest fix: manually create ARQ pool on `app.state` (ASGITransport skips lifespan)

### Next
- Week 3: Atlas Vector Search indexes, hybrid retrieval (vector + BM25 + RRF), reranker, golden eval set

### Open questions
- None for Week 2

### Measured numbers
- Unit tests: 11/11 pass
- Integration tests: 15/15 pass (auth 9 + health 1 + documents 5)
- Total: 36/36 pass, ~14.7 s
- ruff: 0 errors (44 files)
- mypy: 0 errors (34 source files)

---

## Week 1 — Setup and Auth
**Status:** Complete
**Goal:** Sign up, log in, call a protected route locally; CI is green.

### Done
- [x] `backend/pyproject.toml` with all runtime + dev dependencies (Python 3.10)
- [x] `.gitignore`, `.env.example`, `README.md`
- [x] `docker-compose.yml` — `mongodb/mongodb-atlas-local` + `redis:7-alpine` with healthchecks
- [x] `app/config.py` — pydantic-settings; all config from env vars
- [x] `app/core/logging.py` — structlog JSON logging; `request_id` via `contextvars.ContextVar`
- [x] `app/core/errors.py` — single error shape `{"error": {"code", "message", "retry_after"}}`
- [x] `app/db/mongo.py` + `app/db/redis.py` — async connection pools; lifespan-managed
- [x] `GET /api/v1/health` — pings Mongo and Redis; returns 503 if either is down
- [x] `app/core/security.py` — `hash_password`, `verify_password`, `create_access_token`, `create_refresh_token`, `decode_token`, `hash_refresh_token`
- [x] `POST /api/v1/auth/signup` — creates user, returns access + refresh tokens (201)
- [x] `POST /api/v1/auth/login` — verifies bcrypt password, returns tokens
- [x] `POST /api/v1/auth/refresh` — verifies sha256(token) stored in Redis, rotates pair
- [x] `get_current_user` dependency — HTTPBearer → JWT decode → Mongo lookup
- [x] `PUT /api/v1/me/company-profile` — upsert turnover, headcount, certs, skills, past projects
- [x] Unit tests (10): password hashing, JWT roundtrip/tamper/expiry, hash determinism
- [x] Integration tests (9): signup, duplicate email, login, wrong password, protected route, missing/invalid token, refresh, invalid refresh
- [x] `.github/workflows/ci.yml` — ruff, mypy, pytest with Mongo+Redis service containers

### Next
- Week 2: GridFS PDF upload, background parsing, section tree, chunks, embeddings, ARQ worker

### Open questions
- None for Week 1

### Measured numbers
- Unit tests: 10/10 pass
- Integration tests: 10/10 pass (requires `docker compose up -d`)
- Total: 20/20 pass, ~10.5 s
- ruff: 0 errors
- mypy: 0 errors (22 source files)

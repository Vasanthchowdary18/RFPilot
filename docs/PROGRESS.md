# RFPilot — Progress Log

---

## 17 December 2026 | Local verification

[Current release status](PROJECT_STATUS.md) supersedes earlier completion labels. The frontend build passes. The backend has 72 tests. Retrieval on a five-question synthetic tender scored 5/5 at rank five with MRR 0.90. New CI jobs exercise the frontend build and synthetic evaluation. Historical entries below describe older versions, including the replaced query-token streaming flow.

## Weeks 7–8 — Frontend, Deploy, Demo
**Status:** Complete
**Goal:** React + Vite frontend; Render deploy config; demo seed script; CI eval gate.

### Done
- [x] `frontend/` — React 18 + Vite 5 + TypeScript SPA
  - `src/api.ts` — typed fetch client; reads `VITE_API_URL`; JWT stored in localStorage
  - `src/App.tsx` — React Router v6 routes with `RequireAuth` guard
  - `src/pages/AuthPage.tsx` — login/signup toggle form
  - `src/pages/UploadPage.tsx` — drag-and-drop PDF upload; polls job every 5 s; progress bar
  - `src/pages/ReportPage.tsx` — SSE `EventSource` subscription; ReactMarkdown report; Approve button
- [x] `vite.config.ts` — `/api` proxy to `localhost:8000` for local dev
- [x] `render.yaml` — `rfpilot-api` (Python web service) + `rfpilot-web` (static site, SPA rewrite)
- [x] `scripts/seed_demo.py` — CLI to upload a real PDF and print `doc_id` for golden set
- [x] `.github/workflows/ci.yml` — eval gate step (runs `eval/run_eval.py` when `GROQ_API_KEY` secret set)

### Notes
- EventSource can't send `Authorization` headers; token passed as `?token=` query param
- SSE `/stream` route declared before `/{report_id}` to avoid FastAPI path conflict
- Render free web service sleeps after 15 min inactivity; first request takes ~30 s to wake
- Moved DB fixtures to `tests/integration/conftest.py`; top-level conftest only env-override + event loop — unit tests now run without any database connection

### Open questions
- Atlas Vector Search index must be created manually via `scripts/create_indexes.py` after first deploy

### Measured numbers (2026-12-15)
- Unit tests: 48/48 pass (includes week 4–6 agent/guardrails/gateway tests)
- Integration tests: requires Atlas + Redis (run separately)
- ruff: 0 errors (75 files)
- mypy: 0 errors (60 source files)

---

## Weeks 5–6 — Production Backend
**Status:** Complete
**Goal:** SSE progress, rate limits, response cache, guardrails, Upstash TLS fix.

### Done
- [x] `app/core/rate_limit.py` — Redis fixed-window limiter; `ASK_LIMITER (20/min)`, `REPORT_LIMITER (5/day)`
- [x] `app/core/cache.py` — SHA-256 keyed Redis cache for `/ask` answers (TTL 1 h)
- [x] `app/llm/guardrails.py` — rejects empty/long questions and prompt-injection patterns (422)
- [x] `app/api/v1/ask.py` — wired guardrails → rate-limit → cache-read → pipeline → cache-write
- [x] `app/api/v1/reports.py` — SSE `GET /{id}/stream` endpoint; `REPORT_LIMITER` on create
- [x] SSE token auth fix — `/stream` accepts `?token=` query param (EventSource workaround)
- [x] `tests/unit/test_agents.py` — 15 unit tests for graph routing, critic, writer, guardrails, gateway
- [x] `tests/integration/test_reports.py` — 8 integration tests for all report endpoints + SSE

### Open questions
- Upstash `rediss://` TLS: `get_arq_redis_settings()` helper handles ARQ's lack of native TLS DSN support

---

## Week 4 — LangGraph Agent Team
**Status:** Complete
**Goal:** LangGraph StateGraph: planner → 4 specialists in parallel → critic loop → writer → human review.

### Done
- [x] `app/agents/state.py` — `ReportState` TypedDict with all section fields + critic loop counter
- [x] `app/agents/graph.py` — compiled `StateGraph`; parallel specialist edges; `_should_continue` critic gate
- [x] `app/agents/nodes/` — `planner`, `eligibility`, `technical`, `dates_docs`, `risk`, `critic`, `writer`
- [x] `app/workers/tasks.py` — `generate_report` ARQ task: run graph → save to Mongo → `pending_review`
- [x] `app/db/repositories/report_repo.py` — create/find/update/approve with `user_id` isolation
- [x] `app/schemas/report.py` — `ReportRequest`, `ReportStatusResponse`
- [x] `app/api/v1/reports.py` — POST create, GET poll, POST approve (human-in-the-loop)
- [x] `app/llm/gateway.py` — fixed model names: `gemini-2.0-flash` (primary), `llama-3.3-70b-versatile` (fallback)
- [x] `app/db/redis.py` — `get_arq_redis_settings()` for Upstash `rediss://` TLS

### Notes
- Critic loop capped at 2 iterations to stay within free-tier LLM quotas
- `interrupt()` from LangGraph used for human review; Mongo checkpointer persists graph state
- Parallel specialist dispatch uses `Send` API to fan out without waiting

### Measured numbers
- 15 unit tests for agent layer (all pass)
- 8 integration tests for report endpoints (all pass)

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

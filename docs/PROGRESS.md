# RFPilot — Progress Log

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

# RFPilot — Progress Log

---

## Week 1 — Setup and Auth
**Status:** In progress  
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

# RFPilot — Interview Notes

Concepts worth explaining in a technical interview, captured as we build.

---

## Week 1 — Auth & Setup

### Why store sha256(refresh_token) in Redis instead of the raw token?
If Redis is compromised (memory dump, misconfigured ACL), the attacker gets hashes, not live tokens. A SHA-256 hex digest cannot be reversed to a valid JWT. On `/refresh` we hash the incoming token and compare — same security guarantee at zero extra cost.

### Why use `contextvars.ContextVar` for `request_id` instead of a thread-local?
FastAPI is async: a single OS thread serves many concurrent requests via an event loop. Thread-locals would share one value across all concurrent tasks on the same thread. `ContextVar` is task-scoped — each async task (i.e. each request) gets its own copy, and it flows through `await` chains automatically.

### Why bcrypt for passwords, not SHA-256?
SHA-256 is a fast hash (billions of ops/second on a GPU). bcrypt has a configurable cost factor that makes it deliberately slow (~100 ms/hash). This means an attacker who steals the hash database needs months on a GPU cluster to crack a single password, not milliseconds.

### What is the difference between `access_token` and `refresh_token`?
- **Access token** (15 min TTL): stateless — the server verifies the signature; no DB lookup. Short TTL limits the blast radius if stolen.
- **Refresh token** (7 days TTL): stored (hashed) server-side in Redis. The server can revoke it by deleting the Redis key. On use, we rotate: delete the old key and issue a new pair. This is called **refresh token rotation** and prevents replay attacks after a token is stolen.

### Why `mongodb/mongodb-atlas-local` instead of `mongo:latest`?
Atlas-local emulates Atlas-specific features locally: Vector Search indexes, Atlas Search (BM25), and the `$search` aggregation stage. Using the same image in dev and CI prevents "works locally, fails on Atlas" surprises.

### What is the `lifespan` context manager in FastAPI?
FastAPI 0.95+ recommends a single `@asynccontextmanager` function for startup/shutdown instead of the deprecated `on_event` hooks. Code before `yield` runs at startup (open DB pools), code after `yield` runs at shutdown (close pools). It also makes the lifecycle testable — wrap the app in a test that enters the context.

### Why add a `jti` (JWT ID) claim to tokens?
`exp` has second-level precision. Two tokens issued for the same user within the same second are byte-for-byte identical, which means refresh token rotation (old ≠ new) silently breaks. A random UUID `jti` makes every token globally unique regardless of timing. It also enables future token revocation by `jti` blacklisting.

### Why session-scope the event loop in pytest when using Motor?
Motor's connection pool binds to the asyncio event loop that was running when it was created. pytest-asyncio's default "function" scope creates a new loop for each test. The second test's new loop is a different object from the one Motor was initialised on — Motor calls `loop.run_in_executor()` on the original (now-closed) loop and raises `RuntimeError: Event loop is closed`. Fix: set both `asyncio_default_fixture_loop_scope = "session"` and `asyncio_default_test_loop_scope = "session"` so all async code shares one loop for the entire session.

---

## Week 3 — Hybrid RAG

### Why hybrid retrieval (vector + BM25) instead of just one?
Vector search (cosine similarity on embeddings) finds semantically similar text — good when the user paraphrases or uses synonyms. BM25 (Lucene full-text) finds exact keyword matches — good for acronyms, ISO numbers, vendor names. Neither alone is sufficient: an RFP that says "ISO/IEC 27001:2013" may not match "ISO 27001" by vector but will match by BM25. Combining both covers more ground.

### What is Reciprocal Rank Fusion (RRF)?
RRF merges two ranked lists without normalizing scores. For each document d: `RRF(d) = Σ 1/(k + rank_i(d))` where k=60. It's scale-free — vector scores (cosine) and BM25 scores (Lucene) live on completely different scales. RRF only uses ranks, so no normalization is needed. Empirically hard to beat on hybrid retrieval benchmarks (Cormack et al., 2009).

### Why a cross-encoder reranker after RRF?
The bi-encoder (fastembed) encodes query and chunk independently — fast but less accurate. A cross-encoder reads (query, chunk) together as a single input, letting attention heads interact across both — more accurate but O(n) in chunk count. We run it only on the ~20 RRF results, not the whole collection. This two-stage pattern (fast retrieval → precise rerank) is standard in production RAG systems.

### Why query rewriting before retrieval?
Users ask conversational questions ("what certs do we need?"). RFP documents use formal language ("ISO 27001 certification is mandatory for the vendor"). The LLM rewrites the question to match the document's vocabulary. If the LLM fails (rate limit, no key), we fall back to the original question — retrieval still works, just less precisely.

### What is the small-to-big retrieval pattern?
Small child chunks (128 tokens) are embedded and searched — small vectors give better precision. But 128 tokens is often too short for an LLM to generate a well-grounded answer. We store larger parent chunks (512 tokens) and after finding the right child via search, we return its parent to the LLM. The search benefits from child precision; the LLM gets parent context.

---

## Week 2 — Ingestion Pipeline

### Why GridFS instead of S3/GCS for PDF storage?
GridFS splits files into 255 KB chunks stored in `fs.files` (metadata) and `fs.chunks` (binary). Motor's `AsyncIOMotorGridFSBucket` wraps this transparently. For this project: zero extra services (Atlas free tier includes it), files and metadata stay in the same DB (no sync), and the Atlas 512 MB free storage fits dozens of RFP PDFs (1–10 MB each).

### Why ARQ for background jobs instead of Celery?
ARQ is fully async (uses `asyncio`), backed by Redis, and runs inside the same process as FastAPI via the lifespan — no separate worker dyno needed. That fits the free-tier single-dyno constraint. Celery is sync-first and heavier. ARQ tasks are just `async def` functions decorated with nothing — very low overhead.

### Why parent-child chunking ("small-to-big retrieval")?
Small chunks (128 tokens) are embedded and searched — small vectors give better precision for similarity search. But a 128-token snippet is often too short for an LLM to answer well. So we store a larger parent chunk (512 tokens) and return it at retrieval time, using the child only for the similarity search. The tradeoff: more storage, but better answer quality.

### Why fastembed instead of calling an embedding API?
fastembed runs BAAI/bge-small-en-v1.5 locally on CPU — no API calls, no cost, no rate limits. BAAI/bge-small-en-v1.5 is 384 dimensions (smaller = cheaper to store in Atlas) and ranks well on MTEB for retrieval tasks. The tradeoff: first run downloads ~130 MB model; subsequent runs use the cached model.

### Why `run_in_executor` for parsing and embedding?
PyMuPDF, pdfplumber, and fastembed are synchronous C extensions. Calling them directly in an async function blocks the event loop for the entire parse/embed duration (seconds for a 200-page PDF). `run_in_executor(None, ...)` moves the call to a thread from the default thread pool, letting the event loop continue serving other requests.

### Why does `ASGITransport` skip the ASGI lifespan in tests?
`ASGITransport(app=app)` sends raw ASGI requests directly without calling the lifespan context. This is intentional — we manage Mongo/Redis connections ourselves in the session-scoped `_init_connections` fixture (Motor must stay on one event loop). But it means `app.state.arq_pool` is never set. Fix: manually `create_pool(...)` and assign `app.state.arq_pool` in the `client` fixture before yielding, then `aclose()` it on teardown.

### One error shape everywhere — why?
Front-ends and API clients parse a single shape rather than handling `{"detail": ...}` (FastAPI default), `{"message": ...}`, and other variants. `{"error": {"code", "message", "retry_after"}}` is machine-readable (clients branch on `code`) and human-readable (clients show `message`). `retry_after` supports rate-limiting without a separate header.

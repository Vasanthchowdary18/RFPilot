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

### One error shape everywhere — why?
Front-ends and API clients parse a single shape rather than handling `{"detail": ...}` (FastAPI default), `{"message": ...}`, and other variants. `{"error": {"code", "message", "retry_after"}}` is machine-readable (clients branch on `code`) and human-readable (clients show `message`). `retry_after` supports rate-limiting without a separate header.

"""FastAPI application entry point.

Lifespan:   opens Mongo + Redis pools on startup, creates ARQ pool, closes on shutdown.
Middleware: injects a request_id into every request so all log lines for a
            single HTTP call share the same ID.
Routers:    all mounted under /api/v1.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import arq.connections
from arq.worker import Worker
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.errors import AppError, app_error_handler
from app.core.logging import configure_logging, get_logger, new_request_id, request_id_var
from app.db import mongo, redis
from app.db.redis import get_arq_redis_settings
from app.workers.settings import WorkerSettings

# Configure structlog before any logger is created.
configure_logging(settings.log_level)
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    log.info("startup", env=settings.app_env)
    await mongo.connect()
    await redis.connect()

    # ARQ pool — shared across all requests via app.state.
    # Enqueuing a job is just a Redis LPUSH; this pool stays open for the
    # lifetime of the process.
    app.state.arq_pool = await arq.connections.create_pool(get_arq_redis_settings())
    log.info("arq_pool_ready")

    worker = Worker(
        functions=WorkerSettings.functions,
        redis_pool=app.state.arq_pool,
        handle_signals=False,
        max_jobs=WorkerSettings.max_jobs,
        poll_delay=WorkerSettings.poll_delay,
        job_timeout=WorkerSettings.job_timeout,
    )

    async def supervise() -> None:
        while True:
            try:
                await worker.main()
            except Exception:
                log.exception("worker_failed")
            await asyncio.sleep(5)

    task = asyncio.create_task(supervise()) if settings.embedded_worker else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        active = list(worker.tasks.values())
        for job in active:
            job.cancel()
        await asyncio.gather(*active, return_exceptions=True)
        await app.state.arq_pool.aclose()
        await mongo.disconnect()
        await redis.disconnect()


app = FastAPI(
    title="RFPilot API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── Exception handlers ────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin.rstrip("/")],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]


# ── Request-ID middleware ─────────────────────────────────────────────────────
@app.middleware("http")
async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    """Stamp every request with a UUID so logs can be correlated."""
    rid = request.headers.get("X-Request-ID") or new_request_id()
    token = request_id_var.set(rid)
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    request_id_var.reset(token)
    return response


# ── Routers ───────────────────────────────────────────────────────────────────
from app.api.v1 import ask, auth, documents, health, jobs, me, reports, workspace  # noqa: E402

app.include_router(workspace.router, prefix="/api/v1")
app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(me.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(ask.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")

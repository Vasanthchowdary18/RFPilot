"""FastAPI application entry point.

Lifespan:   opens Mongo + Redis pools on startup, closes them on shutdown.
Middleware: injects a request_id into every request so all log lines for a
            single HTTP call share the same ID.
Routers:    all mounted under /api/v1.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.config import settings
from app.core.errors import AppError, app_error_handler
from app.core.logging import configure_logging, get_logger, new_request_id, request_id_var
from app.db import mongo, redis

# Configure structlog before any logger is created.
configure_logging(settings.log_level)
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:  # noqa: ARG001
    log.info("startup", env=settings.app_env)
    await mongo.connect()
    await redis.connect()
    yield
    log.info("shutdown")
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
from app.api.v1 import auth, health, me  # noqa: E402  (import after app is created)

app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(me.router, prefix="/api/v1")

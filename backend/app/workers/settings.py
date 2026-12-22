"""ARQ worker settings.

ARQ is a Redis-backed async job queue. We run the worker inside the same
process as FastAPI (via the lifespan) rather than as a separate service,
which fits the free-tier constraint of a single Render web dyno.

WorkerSettings tells ARQ:
  - which Redis to connect to
  - which async functions are available as tasks (the `functions` list)
  - how many jobs to run concurrently

on_startup / on_shutdown are called by the ARQ worker process when running
standalone (`arq app.workers.settings.WorkerSettings`). A standalone worker is
a separate process, so it must open its own Mongo + Redis clients; the FastAPI
lifespan only opens them for the web process.
"""

from typing import Any

from app.config import settings
from app.db import mongo, redis
from app.db.redis import get_arq_redis_settings
from app.workers.tasks import generate_report, ingest_document


async def on_startup(ctx: dict[str, Any]) -> None:
    """Open Mongo + Redis connections when the worker starts standalone."""
    await mongo.connect()
    await redis.connect()


async def on_shutdown(ctx: dict[str, Any]) -> None:
    """Close Mongo + Redis connections when the worker shuts down."""
    await mongo.disconnect()
    await redis.disconnect()


class WorkerSettings:
    # ARQ only runs functions listed here; an enqueued job whose name is not
    # registered fails with "function not found".
    functions: list[Any] = [ingest_document, generate_report]
    redis_settings = get_arq_redis_settings()
    max_jobs = 1 if settings.production else 4
    # Reduce idle Redis traffic on limited cloud plans.
    poll_delay = 5.0 if settings.production else 0.5
    job_timeout = 600
    on_startup = on_startup
    on_shutdown = on_shutdown

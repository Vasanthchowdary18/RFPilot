"""Integration-test fixtures — opens Mongo + Redis once per session.

These fixtures are scoped to this directory (tests/integration/) so that
pure unit tests (tests/unit/) are not forced to connect to a database.

Requires `docker compose up -d` or Atlas + Redis to be reachable.
"""

from collections.abc import AsyncGenerator

import arq.connections
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db import mongo, redis
from app.db.redis import get_arq_redis_settings


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _init_connections() -> AsyncGenerator[None, None]:
    """Open Mongo + Redis once; wipe test collections before AND after the session.

    Wiping before ensures a previous failed teardown doesn't leave stale data
    that breaks the first test of a new run.
    """
    await mongo.connect()
    await redis.connect()

    # Pre-test cleanup (handles stale data from a previous failed run).
    db = mongo.get_db()
    await db["users"].drop()
    await db["company_profiles"].drop()
    r = redis.get_redis()
    await r.flushdb()

    yield

    # Post-test cleanup.
    await db["users"].drop()
    await db["company_profiles"].drop()
    await r.flushdb()
    await mongo.disconnect()
    await redis.disconnect()


@pytest_asyncio.fixture(autouse=True)
async def reset_request_limits() -> None:
    """Independent scenarios share a single test client IP and the test Redis DB."""
    pool = redis.get_redis()
    keys = [key async for key in pool.scan_iter(match="rl:*")]
    if keys:
        await pool.delete(*keys)


@pytest_asyncio.fixture(scope="session")
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Session-scoped httpx client wired to the FastAPI ASGI app.

    ASGITransport does not trigger the ASGI lifespan, so we manually create
    the ARQ pool and attach it to app.state — mirroring exactly what the
    lifespan does in production.
    """
    from app.main import app

    # Create the ARQ pool that endpoints expect on app.state.
    arq_pool = await arq.connections.create_pool(get_arq_redis_settings())
    app.state.arq_pool = arq_pool

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await arq_pool.aclose()


@pytest_asyncio.fixture(scope="session")
async def async_client(client: AsyncClient) -> AsyncClient:
    """Alias kept for backward-compat with tests that import async_client."""
    return client


@pytest_asyncio.fixture(scope="session")
async def db():
    """Return the test Motor database (session-scoped, reuses the open pool)."""
    return mongo.get_db()

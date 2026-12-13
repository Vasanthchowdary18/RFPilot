"""Shared pytest fixtures.

Event loop scoping
------------------
Motor (async MongoDB driver) binds internally to the event loop that was
running when the connection pool was created.  If each test function uses its
own loop (pytest-asyncio's default "function" scope), Motor's pool breaks on
the second test because it still points to the first (now-closed) loop.

Fix: a single session-scoped event loop for the whole test run.  All async
fixtures and tests share it, so Motor never sees a closed loop.

Requires `docker compose up -d` to be running.
"""

import asyncio
from collections.abc import AsyncGenerator

import arq.connections
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db import mongo, redis
from app.workers.settings import get_redis_settings


@pytest.fixture(scope="session")
def event_loop():
    """Single event loop for the entire test session."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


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


@pytest_asyncio.fixture(scope="session")
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Session-scoped httpx client wired to the FastAPI ASGI app.

    ASGITransport does not trigger the ASGI lifespan, so we manually create
    the ARQ pool and attach it to app.state — mirroring exactly what the
    lifespan does in production.  This keeps Motor + Redis on the same event
    loop as _init_connections while still giving the upload endpoint its pool.
    """
    from app.main import app

    # Create the ARQ pool that the upload endpoint expects on app.state.
    arq_pool = await arq.connections.create_pool(get_redis_settings())
    app.state.arq_pool = arq_pool

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await arq_pool.aclose()

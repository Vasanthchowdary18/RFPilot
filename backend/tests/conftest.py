"""Shared pytest configuration — env override + event loop.

The env vars must be set BEFORE app.config is imported anywhere.
MongoDB/Redis fixtures live in tests/integration/conftest.py so that
pure unit tests (tests/unit/) never try to open a database connection.

Requires `docker compose up -d` for integration tests.
"""

import asyncio
import os

# SAFETY: force a separate Mongo database and Redis DB before app.config is
# imported, so a developer's real data (from .env) is never touched.
TEST_DB_NAME = "rfpilot_test"
os.environ["MONGODB_DB_NAME"] = TEST_DB_NAME
os.environ["MONGODB_URL"] = os.environ.get("TEST_MONGODB_URL", "mongodb://127.0.0.1:27017")
_redis_base = os.environ.get("TEST_REDIS_URL") or "redis://localhost:6379"
os.environ["REDIS_URL"] = (
    _redis_base.rstrip("/").rsplit("/", 1)[0] + "/15"
    if _redis_base.count("/") > 2
    else _redis_base + "/15"
)

import pytest  # noqa: E402

from app.config import settings  # noqa: E402

# Hard guard: refuse to run (and wipe anything) unless pointed at the test DB.
if not settings.mongodb_db_name.endswith("_test") or not settings.redis_url.endswith("/15"):
    raise RuntimeError(
        f"Refusing to run tests against db={settings.mongodb_db_name!r} "
        f"redis={settings.redis_url!r}: tests wipe data."
    )


@pytest.fixture(scope="session")
def event_loop():
    """Single event loop for the entire test session.

    Motor (async MongoDB driver) binds to the loop it was created on.
    Using one loop for the whole session prevents 'attached to a different loop'
    errors when Motor's pool is shared across test functions.
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()
